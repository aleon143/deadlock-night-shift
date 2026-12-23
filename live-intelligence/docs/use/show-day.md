# Win probability overlay: checklist for the broadcast PC

For whoever runs OBS on the Windows PC. The program reads the game picture from OBS and draws a
card with each team's chance to win. If anything goes wrong, **hide the overlay source in OBS**: the
broadcast itself is not affected.

## Once: set up the PC

- [ ] A current OBS is installed (tested with 33 on a Mac), canvas and output **1920x1080** (*Settings → Video*).
- [ ] Copy `night-shift-live.zip` to the PC. Right-click it → *Properties* → tick **Unblock** if it is there
      (Windows marks downloaded files) → *Extract All* → delete what is proposed after your user name, so that it
      says `C:\Users\<you>` → *Extract*.
- [ ] Double-click `1-setup.cmd` in the new folder and wait for **READY** (a few minutes; Windows may ask
      for permission once). Rather do it by hand? [windows-manual-setup.md](windows-manual-setup.md)
- [ ] **A clean game scene.** One OBS scene with the game and all league graphics (team names, clock,
      match ID in the bottom right corner), **without** the overlay.
- [ ] **The on-air scene** contains that clean scene as a source, and above it a **Browser** source:
      address `http://127.0.0.1:8765/overlay/`, width 1920, height 1080, *Refresh browser when scene
      becomes active* on.
- [ ] Virtual camera (gear next to *Start Virtual Camera*): output type **Scene**, the **clean** scene.

## Once: test it with a recording (about two hours)

- [ ] Play a recorded show with two or more games in the clean scene, and let OBS **stream or record**
      as on a real show.
- [ ] Before the first draft: open the program's folder in Explorer, click into the address bar, type
      `powershell`, Enter. There, type `.\2-start.cmd -Practice`.
- [ ] `http://127.0.0.1:8765/debug/` shows the game picture with teams, clock, souls and kills.
- [ ] The card shows the right teams and score in **both** games, also after the teams change sides.
- [ ] In Task Manager, end the `python.exe` that uses the most processor time: the card is back by
      itself within about 20 seconds.
- [ ] OBS reports no dropped or skipped frames (*View → Stats*), and the processor is not full.
- [ ] The black window never said `starting it again`, except after the step above.
- [ ] Switch through the real production scenes: the debug page keeps showing the clean scene.

Send back: the text of the black window, the processor load, and the time of anything odd.

## Every show

30 minutes before:

1. [ ] Start OBS, then **Start Virtual Camera**.
2. [ ] **Hide** the overlay source.
3. [ ] Double-click `2-start.cmd`. Wait for `running`. Every line above it says `ok` (a `warn` about a picture that does not
       move is fine while nothing plays).
4. [ ] The debug page shows the clean scene.

First game (the program must run **before the draft**; a start after 0:30 of game time leaves the kill count incomplete):

5. [ ] Look at the card in a browser on this PC, not on air: `http://127.0.0.1:8765/overlay/?bg=dark`
6. [ ] Teams, clock, souls and kills agree with the game. Then show the overlay source.

After the show: Ctrl-C in the black window (answer the question about ending the batch job with `Y`), then
stop the virtual camera.

## If something is wrong

| What you see | What to do |
|---|---|
| Wrong teams or score, or anything that looks silly | Hide the overlay source; show it again when the card is right |
| Card is empty or says *Disconnected* | Right-click the Browser source → *Refresh*. Then look at the black window |
| *Waiting for match* during a game | The picture does not show the game: is the virtual camera started, and set to the clean scene? The program goes on by itself |
| *Signal lost* | Normal for some seconds in a long fight, and in the countdown of a later game. If it stays, look at the debug page: does it show the game with its clock? Do not restart the camera while it does |
| *Calculating* or no number for some seconds in a fight | Normal: the clock could not be read |
| *Reading unreliable* for longer than a minute | Is the clean scene complete and 1080p? See the debug page |
| `no OBS Virtual Camera found` | Restart OBS and start its virtual camera once |
| `port … is in use` | Another black window is still open: close it |
| The black window was closed | Open PowerShell in the program's folder as in the test above and type `.\2-start.cmd -Resume` (in the test: `.\2-start.cmd -Practice -Resume`). Within 30 minutes it goes on with the same game |
| `FAIL text` | Install <https://aka.ms/vs/17/release/vc_redist.x64.exe> and start again |
| Another `FAIL`, or `NOT READY` after setup | Run `1-setup.cmd` again. If it stays, send the text of the black window |

The number is an estimate: weakest in the first ten minutes, and sometimes the favourite loses. The
"Experimental" label can be removed by adding `?experimental=0` to the overlay address.
