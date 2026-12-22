Set Height 960
Source docs/tapes/settings.tape
Output docs/images/status.gif

Hide
Type "export GIT_CONFIG_GLOBAL=/tmp/charlie-demo/behind/gitconfig XDG_CONFIG_HOME=/tmp/charlie-demo/behind/config XDG_DATA_HOME=/tmp/charlie-demo/behind/data" Enter
Type "clear" Enter
Show

Type "charlie search Gmail --type integration" Sleep 400ms Enter
Sleep 5s
Type "charlie status" Sleep 400ms Enter
Sleep 5s
Type "clear" Enter
Type "charlie index --pull" Sleep 400ms Enter
Sleep 5s
Type "charlie status" Sleep 400ms Enter
Sleep 5s
