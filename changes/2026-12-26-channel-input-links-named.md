**The agent's two kinds of channel links have a name each.**
A channel added live (#400) and a channel's own amp (#128 part 5) both gave
the agent an argument called `channel_links`, and the two were merged
cleanly into an `Agent` that did not compile. The live add's is now
`channel_input_links`: the patchbay links into a live-added track's input,
a `livechannel.Links`, which `serve` gives as `pw-link`. `channel_links` stays
part 5's: the look at a channel amp's links by its client. A test makes an
agent with each and checks that neither lands in the other's place.
*(2026-12-26)*
