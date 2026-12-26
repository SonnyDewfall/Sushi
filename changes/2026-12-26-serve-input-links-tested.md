**`serve` is tested to give the agent its input links by their own name.**
The agent's patchbay links for a channel added live are passed by `serve` as
`channel_input_links`, and `channel_links` is left to the channel amps. A
test stops `serve` at the agent it makes and checks both. It fails on the
old name.
*(2026-12-26)*
