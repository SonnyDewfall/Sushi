**A bypass or a parameter between two moves keeps the session.**
A live switch reads Sushi's session once for its group moves, and lets it go
after a step that changes a chain or a uid. Two tests run a move, then a
bypass or a parameter set, then a move, and check the session is read once.
Each fails if its step is taken out of the steps that keep the session.
*(2026-12-26)*
