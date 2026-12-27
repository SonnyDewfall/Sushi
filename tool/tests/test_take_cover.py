"""A take's cover (#228): cover.png in the take's folder, a frame of the
visualiser a page sends when a take stops. Here, what the take side and the
agent do with it: the picture checked as a PNG, written once and atomically,
into the folder of the take the agent itself last stopped, and a take with a
cover still checking clean.

The recorder is real (`recorder_process.RecorderCore`, through
`ui_fake.CoreLink`), writing real takes in a temporary folder, as in
test_agent_record.py, whose agent and helpers these use. The engine, Sushi
and Carla are stood in. The pictures are PNGs made here, byte by byte. What a
page sends and when is test_ui_take_cover.py's.
"""

from __future__ import annotations

import asyncio
import struct
import threading
import zlib
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")
pytest.importorskip("numpy")

from sushi_rig import take  # noqa: E402
from sushi_rig.take import COVER_FILE, TakeError, check_cover, check_take, load_take, repair_take, write_cover  # noqa: E402

from test_agent_record import START, STATUS, STOP, _agents_release_their_pools, call, calls, record_agent, root  # noqa: E402,F401
from test_take import record, start  # noqa: E402


def png(width=8, height=8, shade=0x40) -> bytes:
    """A whole PNG, RGB, `width` by `height`, of one shade."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + bytes([shade, 255 - shade, shade // 2]) * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


# --------------------------------------------------------------------------- #
# The picture, and the take with it
# --------------------------------------------------------------------------- #

def test_a_png_will_do_as_a_cover():
    assert check_cover(png()) == []
    assert check_cover(png(512, 512)) == []
    assert check_cover(png(1024, 300)) == []


@pytest.mark.parametrize("data, said", [
    (b"", "no picture was sent"),
    (None, "no picture was sent"),
    (b"GIF89a" + bytes(100), "not a PNG"),
    (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "not a PNG"),
    (png()[:40], "cut short"),
    (b"\x89PNG\r\n\x1a\n" + bytes(60), "does not start with its header"),
    (png(1025, 10), "1025 by 10: a cover is at most 1024 a side"),
    (png(0, 10), "0 by 10"),
    (png() + b"trailing", "does not end with its end chunk"),
])
def test_what_is_not_a_small_png_is_refused_with_why(data, said):
    (problem,) = check_cover(data)
    assert said in problem


def test_a_picture_larger_than_a_cover_is_refused_before_it_is_read():
    big = png() + bytes(take.COVER_MAX_BYTES)
    assert "more than a cover's" in check_cover(big)[0]


def finished(tmp_path, name="riff-idea"):
    record(start(tmp_path, name))
    take.finish_take(tmp_path / name, {}, measured_by="test")
    return tmp_path / name


def test_a_cover_is_written_whole_into_the_take_and_the_first_one_stays(tmp_path):
    folder = finished(tmp_path)
    first, second = png(shade=0x10), png(shade=0xE0)
    assert write_cover(folder, first) == folder / COVER_FILE
    assert (folder / COVER_FILE).read_bytes() == first
    with pytest.raises(FileExistsError, match="has a cover already"):
        write_cover(folder, second)
    assert (folder / COVER_FILE).read_bytes() == first, "the first written stays"
    assert sorted(p.name for p in folder.iterdir() if p.name.startswith(".")) == [], "nothing half-written left"


def test_of_covers_sent_at_once_exactly_one_is_written(tmp_path):
    """Pages sending together: each write in a thread, as the agent's are."""
    folder = finished(tmp_path)
    pictures = [png(shade=s) for s in range(0, 160, 10)]
    outcomes = []
    gate = threading.Barrier(len(pictures))

    def send(data):
        gate.wait()
        try:
            write_cover(folder, data)
            outcomes.append(("written", data))
        except FileExistsError:
            outcomes.append(("refused", data))

    threads = [threading.Thread(target=send, args=(p,)) for p in pictures]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    written = [data for how, data in outcomes if how == "written"]
    assert len(written) == 1 and len(outcomes) == len(pictures)
    assert (folder / COVER_FILE).read_bytes() == written[0]


def test_a_cover_is_refused_for_a_folder_that_is_not_a_take_and_for_bytes_that_are_not_one(tmp_path):
    with pytest.raises(TakeError, match="is not a take"):
        write_cover(tmp_path, png())
    assert not (tmp_path / COVER_FILE).exists()
    folder = finished(tmp_path)
    with pytest.raises(TakeError, match="not a PNG"):
        write_cover(folder, b"not a picture")
    assert not (folder / COVER_FILE).exists()


def test_a_failed_write_leaves_no_cover_and_nothing_half_written(tmp_path, monkeypatch):
    folder = finished(tmp_path)

    def full(path, data):
        Path(path).with_name(f".{Path(path).name}.tmp").write_bytes(data[:10])
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(take, "_write_atomic", full)
    with pytest.raises(OSError, match="No space"):
        write_cover(folder, png())
    assert sorted(p.name for p in folder.iterdir() if "cover" in p.name) == []


def test_a_take_with_a_cover_checks_and_repairs_as_it_did_without_one(tmp_path):
    """take check reads only what take.yaml names, so a cover is no problem;
    take repair touches the stems alone, and leaves the cover as it was."""
    folder = finished(tmp_path)
    assert check_take(load_take(folder)) == []
    without = repair_take(folder)
    write_cover(folder, png())
    assert check_take(load_take(folder)) == []
    assert repair_take(folder) == without
    assert COVER_FILE not in without[0] and COVER_FILE not in without[1]
    assert (folder / COVER_FILE).read_bytes() == png()


def test_sushi_rig_take_check_says_ok_of_a_take_with_a_cover(tmp_path, capsys):
    from sushi_rig import cli

    folder = finished(tmp_path)
    write_cover(folder, png())
    assert cli.main(["take", "check", str(folder)]) == 0
    assert "riff-idea: ok, 4 stem(s)" in capsys.readouterr().out


def test_a_takes_summary_says_whether_it_has_a_cover(tmp_path):
    folder = finished(tmp_path)
    assert take.take_summary(folder)["cover"] is False
    assert take.take_summary(folder)["cover_v"] is None
    write_cover(folder, png())
    summary = take.take_summary(folder)
    assert summary["cover"] is True and summary["problems"] == []
    assert summary["cover_v"] == take.cover_version(folder) and summary["cover_v"]
    assert take.take_summary(tmp_path / "nothing")["cover"] is False
    assert take.take_summary(tmp_path / "nothing")["cover_v"] is None


def test_a_cover_written_later_under_the_same_name_is_another_version(tmp_path):
    """A retake under the same name archives the first take, cover and all,
    and its own cover is another version: another address for a page, which
    then shows the new picture rather than the one it has (#228)."""
    import os

    folder = finished(tmp_path)
    write_cover(folder, png(shade=0x10))
    first = take.cover_version(folder)
    archived = tmp_path / "_archive" / "riff-idea"
    archived.parent.mkdir()
    os.rename(folder, archived)
    folder = finished(tmp_path)
    assert take.cover_version(folder) is None
    write_cover(folder, png(shade=0xE0))
    assert take.cover_version(folder) not in (None, first)
    assert take.cover_version(archived) == first


def test_a_cover_written_after_the_list_was_read_is_in_the_next_list(tmp_path):
    finished(tmp_path)
    cache: dict = {}
    assert take.list_takes(tmp_path, cache=cache)["takes"][0]["cover"] is False
    write_cover(tmp_path / "riff-idea", png())
    assert take.list_takes(tmp_path, cache=cache)["takes"][0]["cover"] is True


# --------------------------------------------------------------------------- #
# The agent: POST /record/cover, and GET /record's last_take
# --------------------------------------------------------------------------- #

def cover(name="riff-idea", data=None, **more):
    return ("POST", f"/record/cover?take={name}", {"data": png() if data is None else data,
                                                    "headers": {"Content-Type": "image/png"}, **more})


def test_the_take_that_has_just_stopped_gets_the_cover_a_page_sends(root):
    agent, _, _, _ = record_agent(root)
    _, (_, idle), _ = calls(agent, START, STATUS, STOP)
    (status, said), (_, now), (_, listed) = calls(agent, cover(), STATUS, ("GET", "/takes", {}))
    assert status == 200, said
    version = take.cover_version(root / "takes" / "riff-idea")
    address = f"/takes/riff-idea/cover.png?v={version}"
    assert said == {"ok": True, "name": "riff-idea", "cover": address, "cover_v": version,
                    "said": "riff-idea has a cover"}
    assert (root / "takes" / "riff-idea" / COVER_FILE).read_bytes() == png()
    assert now["state"] == "idle" and now["last_take"] == {"name": "riff-idea", "cover": address, "cover_v": version}
    assert listed["takes"][0]["cover"] is True and listed["takes"][0]["problems"] == []
    assert listed["takes"][0]["cover_v"] == version
    assert check_take(load_take(root / "takes" / "riff-idea")) == []


def test_the_cover_is_served_as_a_picture_that_runs_nothing(root):
    agent, _, _, _ = record_agent(root)
    calls(agent, START, STOP, cover())

    async def go():
        from aiohttp.test_utils import TestClient, TestServer

        async with TestClient(TestServer(agent.app())) as client:
            response = await client.get(f"/takes/riff-idea/cover.png?v={take.cover_version(root / 'takes' / 'riff-idea')}")
            return response.status, dict(response.headers), await response.read()

    status, headers, body = asyncio.run(go())
    assert status == 200 and body == png()
    assert headers["Content-Type"] == "image/png" and headers["X-Content-Type-Options"] == "nosniff"
    assert "Content-Disposition" not in headers, "shown, not downloaded"
    assert headers["Content-Security-Policy"] == "sandbox; default-src 'none'"


def test_idle_says_the_last_take_without_a_cover_until_one_is_sent(root):
    agent, _, _, _ = record_agent(root)
    (_, before), _, _, (_, after) = calls(agent, STATUS, START, STOP, STATUS)
    assert before["last_take"] is None, "no take has stopped here yet"
    assert after["last_take"] == {"name": "riff-idea", "cover": None, "cover_v": None}


def test_of_two_pages_covers_the_first_is_kept_and_the_second_refused(root):
    agent, _, _, _ = record_agent(root)
    first, second = png(shade=0x10), png(shade=0xE0)
    _, _, (one, said_one), (two, said_two) = calls(agent, START, STOP, cover(data=first), cover(data=second))
    assert one == 200, said_one
    assert (two, said_two["code"]) == (409, "cover_exists") and "the first one stays" in said_two["reason"]
    assert (root / "takes" / "riff-idea" / COVER_FILE).read_bytes() == first


def test_a_cover_before_any_take_has_stopped_is_refused(root):
    agent, _, _, _ = record_agent(root)
    status, said = calls(agent, cover())[0]
    assert (status, said["code"]) == (409, "no_take")
    assert not (root / "takes").exists()


def test_a_cover_for_another_take_than_the_last_stopped_is_refused_and_nothing_written(root):
    agent, _, _, _ = record_agent(root)
    calls(agent, START, STOP)
    for name in ("other", "..%2F..%2Fescape", "riff-idea%2F..%2Fx", ""):
        status, said = calls(agent, cover(name))[0]
        assert (status, said["code"]) == (409, "not_latest"), name
    assert not (root / "takes" / "riff-idea" / COVER_FILE).exists()
    assert sorted(p.name for p in root.rglob(COVER_FILE)) == []


def test_once_another_take_starts_the_last_one_gets_no_cover(root):
    """A cover is for the take that has just stopped: a late one is refused,
    never put on the take now recording, even under the same name (that
    start archived the earlier one)."""
    agent, _, _, _ = record_agent(root)
    _, _, _, (status, said), (_, now) = calls(agent, START, STOP, START, cover(), STATUS)
    assert (status, said["code"]) == (409, "no_take")
    assert now["state"] == "recording" and "last_take" not in now
    assert sorted(p.name for p in root.rglob(COVER_FILE)) == []


def test_a_cover_naming_another_start_of_the_same_name_is_refused_and_one_naming_none_is_kept(root):
    """`take_id`, where the page sends it, says which take of that name it
    means: the one stopped before a take of the same name was started and
    stopped is refused, never put on the later one's folder (#508's
    review). The later one's own is kept, and a cover naming no start is
    taken for the last stopped, as before."""
    agent, _, _, _ = record_agent(root)
    (_, one), _, (_, two), (_, stopped) = calls(agent, START, STOP, START, STOP)
    assert one["take_id"] and two["take_id"] and one["take_id"] != two["take_id"], (one, two)
    assert stopped["take_id"] == two["take_id"], "the stop says which take it was"
    named = lambda take_id: cover(f"riff-idea&take_id={take_id}")  # noqa: E731
    (status, said), = calls(agent, named(one["take_id"]))
    assert (status, said["code"]) == (409, "not_latest"), said
    assert sorted(p.name for p in root.rglob(COVER_FILE)) == []
    (status, said), = calls(agent, named(two["take_id"]))
    assert status == 200, said
    (status, said), = calls(agent, cover())
    assert (status, said["code"]) == (409, "cover_exists"), "no take_id: the last stopped, as before"


def test_a_cover_naming_a_start_is_kept_where_the_stop_named_none(root, monkeypatch):
    """A recorder from before `take_id` (#506) says none at its stop, so the
    agent has none to compare: a page's cover naming one is taken for the
    last stopped take, as one naming none is (#508's re-review)."""
    from sushi_rig.recorder_process import RecorderCore

    stop = RecorderCore.stop

    def older(self, *args, **kwargs):
        answer = stop(self, *args, **kwargs)
        answer.pop("take_id", None)
        return answer

    monkeypatch.setattr(RecorderCore, "stop", older)
    agent, _, _, _ = record_agent(root)
    (_, started), (_, stopped) = calls(agent, START, STOP)
    assert started["take_id"] and "take_id" not in stopped, (started, stopped)
    (status, said), = calls(agent, cover(f"riff-idea&take_id={started['take_id']}"))
    assert status == 200, said
    assert (root / "takes" / "riff-idea" / COVER_FILE).read_bytes() == png()


@pytest.mark.parametrize("meanwhile", [(START,), (START, STOP)], ids=["started", "started and stopped"])
def test_a_take_started_while_a_cover_was_coming_in_does_not_get_it(root, meanwhile):
    """The cover's body is still arriving when the next take starts, under
    the same name: the stopped take is archived and a new folder made. The
    cover is refused, and neither take has one, even once that take has
    stopped too and is the last stopped under the same name: told apart by
    the stop, not the name. The second take's own cover is then kept."""
    from aiohttp.test_utils import TestClient, TestServer

    agent, _, _, _ = record_agent(root)
    data = png()

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            for method, path, kwargs in (START, STOP):
                assert (await client.request(method, path, **kwargs)).status == 200
            half_sent, started = asyncio.Event(), asyncio.Event()

            async def body():
                yield data[:20]
                half_sent.set()
                await started.wait()
                yield data[20:]

            async def send_cover():
                method, path, kwargs = cover(data=body())
                response = await client.request(method, path, **kwargs)
                return response.status, await response.json()

            sending = asyncio.ensure_future(send_cover())
            await half_sent.wait()
            await asyncio.sleep(0.2)  # the agent is reading the body by now
            for method, path, kwargs in meanwhile:
                began = await client.request(method, path, **kwargs)
                assert began.status == 200, await began.text()
            started.set()
            return await sending

    status, said = asyncio.run(go())
    assert (status, said["code"]) == (409, "no_take"), said
    assert sorted(p.relative_to(root) for p in root.rglob(COVER_FILE)) == []
    if meanwhile[-1] is STOP:
        second = png(shade=0xE0)
        assert calls(agent, cover(data=second))[0][0] == 200
        assert sorted(p.relative_to(root) for p in root.rglob(COVER_FILE)) == [Path("takes/riff-idea") / COVER_FILE]
        assert (root / "takes" / "riff-idea" / COVER_FILE).read_bytes() == second


def test_a_take_finished_by_a_rig_stop_gets_its_cover(root):
    agent, _, _, _ = record_agent(root)
    _, (status, answer), (covered, said) = calls(agent, START, ("POST", "/rig/down", {"json": {}}), cover())
    assert status == 200 and answer["take"]["name"] == "riff-idea"
    assert covered == 200, said
    assert (root / "takes" / "riff-idea" / COVER_FILE).read_bytes() == png()


def test_bytes_that_are_not_a_png_are_refused_and_nothing_written(root):
    agent, _, _, _ = record_agent(root)
    _, _, (status, said) = calls(agent, START, STOP, cover(data=b"<html><script>alert(1)</script></html>"))
    assert (status, said["code"]) == (400, "not_png") and "not a PNG" in said["reason"]
    assert not (root / "takes" / "riff-idea" / COVER_FILE).exists()


def test_a_picture_over_the_limit_is_413_by_its_length_and_not_written(root):
    """Refused by its Content-Length, before a byte of it is read: the
    reason gives the length it declared, not what had been read."""
    agent, _, _, _ = record_agent(root)
    big = png() + bytes(4 * take.COVER_MAX_BYTES)
    _, _, (status, said) = calls(agent, START, STOP, cover(data=big))
    assert (status, said["code"]) == (413, "too_large")
    assert said["reason"] == f"a cover is at most {take.COVER_MAX_BYTES} bytes, and this is {len(big)}"
    assert not (root / "takes" / "riff-idea" / COVER_FILE).exists()


def test_a_body_sent_without_a_length_is_read_no_further_than_the_limit(root, monkeypatch):
    """Chunked: no Content-Length to refuse it by, so it is counted as it
    comes, and refused once it is past the limit, not read to its end.

    What is counted is what the handler reads (`_read_body`, through the
    request it is given), not what the client sent: once the handler has
    answered, aiohttp may go on draining the rest of the body to keep the
    connection, which is aiohttp's and not the handler's, so this test says
    nothing of it."""
    import sushi_rig.agent as agent_module

    agent, _, _, _ = record_agent(root)
    read: list[int] = []
    real = agent_module._read_body

    class Counted:
        """The request as `_read_body` uses it, its body's reads counted."""

        def __init__(self, request):
            self.content_length = request.content_length
            self._content = request.content

        @property
        def content(self):
            return self

        async def read(self, n=-1):
            chunk = await self._content.read(n)
            read.append(len(chunk))
            return chunk

    async def counted(request, limit, what):
        return await real(Counted(request), limit, what)

    async def body():
        for _ in range(64):
            yield bytes(256 * 1024)

    monkeypatch.setattr(agent_module, "_read_body", counted)
    _, _, (status, said) = calls(agent, START, STOP, cover(data=body()))
    assert (status, said["code"]) == (413, "too_large")
    assert not (root / "takes" / "riff-idea" / COVER_FILE).exists()
    assert sum(read) > take.COVER_MAX_BYTES >= sum(read) - read[-1], "read until just past the limit, no further"
    assert sum(read) < 64 * 256 * 1024


def test_a_take_whose_folder_has_gone_is_said_so(root):
    import shutil

    agent, _, _, _ = record_agent(root)
    calls(agent, START, STOP)
    shutil.rmtree(root / "takes" / "riff-idea")
    status, said = calls(agent, cover())[0]
    assert (status, said["code"]) == (409, "no_folder")
    assert not (root / "takes" / "riff-idea").exists()


def test_the_cover_is_written_off_the_loop(root, monkeypatch):
    agent, _, _, _ = record_agent(root)
    calls(agent, START, STOP)
    where = []
    real = take.write_cover

    def watched(folder, data):
        where.append(threading.current_thread() is threading.main_thread())
        return real(folder, data)

    monkeypatch.setattr(take, "write_cover", watched)
    status, _ = calls(agent, cover())[0]
    assert status == 200 and where == [False], "in a worker thread, not the loop's"


def test_a_stopped_take_whose_name_is_not_a_takes_name_gets_no_cover(root, monkeypatch):
    """The folder is the takes folder and the name the recorder answered:
    a name that is not one folder's (a recorder gone wrong) is no take to
    write into, so there is none, and nothing outside the takes is written."""
    agent, _, link, _ = record_agent(root)
    calls(agent, START)
    real = link.ask

    def escaping(request, timeout):
        answer = real(request, timeout)
        return {**answer, "name": "../escaped"} if request.get("op") == "stop" else answer

    monkeypatch.setattr(link, "ask", escaping)
    (stopped, _), (status, said) = calls(agent, STOP, cover("../escaped"))
    assert stopped == 200
    assert (status, said["code"]) == (409, "no_take")
    assert sorted(p.name for p in root.rglob(COVER_FILE)) == []
