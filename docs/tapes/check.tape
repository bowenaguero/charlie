Set Height 760
Source docs/tapes/settings.tape
Output docs/images/check.gif

Hide
Type "cd demo && charlie index content > /dev/null && clear" Enter
Sleep 4s
Show

Type "charlie check --pack Phishing --limit 5" Sleep 400ms Enter
Sleep 6s
Type "clear" Enter
Type "charlie check --strict > /dev/null; echo exit code $?" Sleep 400ms Enter
Sleep 4s
