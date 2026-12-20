# Render with charmbracelet/vhs from the repository root:  vhs docs/demo.tape
Output docs/demo.gif

Set Shell "bash"
Set FontSize 15
Set Width 1200
Set Height 640
Set Padding 16
Set TypingSpeed 40ms
Set Theme "Catppuccin Mocha"

Hide
Type "export NO_COLOR= PS1='$ '" Enter
Type "clear" Enter
Show

Type "deskcheck examples/broken-paper --offline"
Sleep 500ms
Enter
Sleep 4s
