# Explicit Discord mentions

Use these messages in Dave's existing configured complaint/chat channel:

- `Dave, tell @Leo to shut up` (select the real Discord member from autocomplete).
- `Dave, tell Leo to shutup` (exact username or available display name).
- `Dave, @Leo and tell them to shut up`.
- `Dave, tag Leo` or `Dave, say hello to Leo`.

Dave resolves a single member in the same guild and sends a real Discord mention.
These commands reply instantly using fixed playful lines, not Ollama. If the name
is ambiguous, unavailable, or a Discord lookup fails, use a real Discord mention.
No privileged members intent or additional environment variables are required.

Ordinary model replies, mass mentions, role mentions and automatic reply-author
pings are disabled. The explicit route will not tag bots or members without
channel visibility. Notification cooldowns are 30 seconds per requester,
two minutes per target and 10 seconds per server, plus a five-second lookup
cooldown per requester.

A member can say `Dave, stop tagging me` to opt out and
`Dave, allow mentions` to opt back in. Opt-outs and cooldowns are process-local
and reset on restart. Explicit mention exchanges are not added to AI memory.
The feature never reads somebody else's private profile or changes the database.

Use this only for friendly banter with people who welcome it.
