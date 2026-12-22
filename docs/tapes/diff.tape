Set Height 520
Source docs/tapes/settings.tape
Output docs/images/diff.gif

# Make a throwaway branch in the sample content so there is something to compare.
Hide
Type "cd demo/content && git checkout -q -B demo/change master" Enter
Type "echo '# tweak' | tee -a Packs/Phishing/Scripts/CheckEmailAuthenticity/CheckEmailAuthenticity.py Packs/Phishing/Playbooks/playbook-Get_Original_Email_-_Generic_v2.yml" Enter
Type "git -c user.name=demo -c user.email=demo@example.com commit -qam 'demo change' && cd .." Enter
Type "charlie index content > /dev/null && clear" Enter
Sleep 4s
Show

Type "charlie diff master" Sleep 400ms Enter
Sleep 5s
Type "clear" Enter
Type "charlie diff master --output markdown" Sleep 400ms Enter
Sleep 5s

Hide
Type "cd content && git checkout -q -f master && git branch -q -D demo/change" Enter
