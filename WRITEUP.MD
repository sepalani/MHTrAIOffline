# How Loc Lac Solo came together

*Monster Hunter Tri* already had a way into Loc Lac without a fresh login.
After a quest, it takes your hunter straight back to the Tavern. The first
US Gecko code used that same route when you chose **City**.

## Getting through the door

It froze at “Returning to Tavern…” because the game skipped files it
needed on a first visit. The fix was to load those files and put your
hunter in the first player slot. Then the City clock froze without a
server to set it. The patch starts the clock and counts game frames to
keep day and night moving.

## Getting back from a hunt

In **The Jaggi Menace**, you could slay all eight Jaggia and still be
on the quest. Tracing the [game and server code](README.MD#references)
showed where the game waited for confirmation.

The game still decides the result and rewards. The patch also handles
supply pickups and seat reservations locally. Player Search returns an
empty list, and you can edit a message without sending it.

## One patch, three discs

The PAL release moved some code. The Japanese release also stored hunter
and quest board data differently. Each disc now has its own address map,
so [one source file](src/loclac.ppc) builds [three sets of codes](README.MD).
The automated tests cover all three. Full hunts still need in-game testing.
