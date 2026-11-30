"""A stand-in for Sushi's gRPC, for the blend spike (#267): what elkpy 1.3.0
touches when the agent sets a send's gain, and nothing else.

Not Sushi. No audio, no plugins, no MIDI. It answers, with the messages of
elkpy's own sushi_rpc.proto:

- SystemController.GetSushiApiVersion, with elkpy's api_version.proto
  default, so the connection's version check passes;
- AudioGraphController.GetProcessorId and ParameterController.GetParameterId
  for each processor named on the command line, each with one parameter,
  `gain`;
- ParameterController.SetParameterValue: ASYNC_RESPONSE with an id, as
  live.py's "A command's confirmation" reads elkpy, and the value applied
  by an "engine" thread at the next period boundary of a clock running at
  `--period` frames of `--rate` (0: at once), then a SUCCESS notice on
  every SubscribeToAsyncCommandUpdates stream. A model of an audio thread
  taking events at the start of each period, not a measurement of Sushi's;
- ParameterController.GetParameterValue, the read-back.

Each value applied is printed on stdout as `<time.monotonic()> <processor>
<value>`, flushed, for the probe to read: CLOCK_MONOTONIC, the same clock
in both processes on Linux. The first line is `ready <port>`.

    python3 standin_sushi.py --port 51099 --period 256 --rate 48000 clean_send lead_send

Run from an empty scratch directory: elkpy's proto compiler writes its
generated modules into the current one.
"""

from __future__ import annotations

import argparse
import itertools
import os
import queue
import sys
import threading
import time
from concurrent import futures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=51099)
    parser.add_argument("--period", type=int, default=256, help="frames a period; 0 applies at once")
    parser.add_argument("--rate", type=int, default=48000)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("processors", nargs="+")
    args = parser.parse_args()

    # elkpy writes the modules it compiles from the proto beside the script
    # it is run from, when that is first on the path: here, the current
    # directory instead, which the probe makes a scratch one.
    sys.path[0] = os.getcwd()
    import grpc
    from elkpy import grpc_gen
    from elkpy.sushicontroller import sushi_proto

    proto, rpc = grpc_gen.modules_from_proto(str(sushi_proto))
    api_file = os.path.join(os.path.dirname(str(sushi_proto)), "api_version.proto")
    api_version = open(api_file).read().split('default = "')[1].split('"')[0]

    ids = {name: index + 1 for index, name in enumerate(args.processors)}
    names = {v: k for k, v in ids.items()}
    values = {name: 0.0 for name in args.processors}
    lock = threading.Lock()
    subscribers: list[queue.Queue] = []
    counter = itertools.count(1)
    engine: queue.Queue = queue.Queue()
    period_s = args.period / args.rate if args.period else 0.0
    epoch = time.monotonic()

    def status(code: int):
        return proto.CommandStatus(status=code)

    SUCCESS, ASYNC, NOT_FOUND = 1, 2, 5

    def run_engine() -> None:
        """Apply each command at the first period boundary after it arrived,
        in order (so every command that came within one period lands at
        the same boundary, as an audio thread taking its queue at the start
        of each period would apply them), then notify."""
        while True:
            request_id, name, value, arrived = engine.get()
            if period_s:
                boundary = epoch + (int((arrived - epoch) / period_s) + 1) * period_s
                time.sleep(max(0.0, boundary - time.monotonic()))
            with lock:
                values[name] = value
            print(f"{time.monotonic():.6f} {name} {value:.6f}", flush=True)
            notice = proto.AsyncCommandResponse(status=status(SUCCESS), request_id=request_id)
            for subscriber in list(subscribers):
                subscriber.put(notice)

    threading.Thread(target=run_engine, daemon=True).start()

    class System(rpc.SystemControllerServicer):
        def GetSushiApiVersion(self, request, context):
            return proto.GenericStringValue(value=api_version)

    class Graph(rpc.AudioGraphControllerServicer):
        def GetProcessorId(self, request, context):
            if request.value not in ids:
                return proto.ProcessorIdentifierResponse(status=status(NOT_FOUND))
            return proto.ProcessorIdentifierResponse(status=status(SUCCESS), id=ids[request.value])

    class Parameters(rpc.ParameterControllerServicer):
        def GetParameterId(self, request, context):
            if request.processor.id not in names or request.ParameterName != "gain":
                return proto.ParameterIdentifierResponse(status=status(NOT_FOUND))
            return proto.ParameterIdentifierResponse(
                status=status(SUCCESS),
                id=proto.ParameterIdentifier(processor_id=request.processor.id, parameter_id=0))

        def GetParameterValue(self, request, context):
            name = names.get(request.processor_id)
            if name is None:
                return proto.FloatResponse(status=status(NOT_FOUND))
            with lock:
                return proto.FloatResponse(status=status(SUCCESS), value=values[name])

        def SetParameterValue(self, request, context):
            name = names.get(request.parameter.processor_id)
            if name is None:
                return proto.CommandResponse(status=status(NOT_FOUND))
            request_id = next(counter)
            engine.put((request_id, name, request.value, time.monotonic()))
            return proto.CommandResponse(status=status(ASYNC), id=request_id)

    class Notifications(rpc.NotificationControllerServicer):
        def SubscribeToAsyncCommandUpdates(self, request, context):
            mine: queue.Queue = queue.Queue()
            subscribers.append(mine)
            context.add_callback(lambda: subscribers.remove(mine) if mine in subscribers else None)
            while context.is_active():
                try:
                    yield mine.get(timeout=0.2)
                except queue.Empty:
                    continue

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=args.workers))
    rpc.add_SystemControllerServicer_to_server(System(), server)
    rpc.add_AudioGraphControllerServicer_to_server(Graph(), server)
    rpc.add_ParameterControllerServicer_to_server(Parameters(), server)
    rpc.add_NotificationControllerServicer_to_server(Notifications(), server)
    server.add_insecure_port(f"localhost:{args.port}")
    server.start()
    print(f"ready {args.port}", flush=True)
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
