# purrline's demo GIF. From the repo's folder: vhs docs/demo.tape (it writes docs/demo.gif).
# It records docs/demo.sh: preview through the Idle loop and every Reaction, with made-up numbers.
Output docs/demo.gif

Require python3
Set Shell "bash"
Set FontSize 18
Set Width 1060
Set Height 200
Set Padding 20
Set Framerate 10
Env TZ "UTC"  # Reset times in UTC: the GIF shows no one's time zone.

# Start it unseen: its first picture clears the screen.
Hide
Type "clear && bash docs/demo.sh && sleep 5"
Enter
Sleep 500ms
Show

# The demo runs about 20 seconds (its scenes add up to 19), then holds its last picture 5 more:
# stop in that hold, before the prompt comes back.
Sleep 21s
