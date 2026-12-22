from pathlib import Path
p=Path('mobile/android/focus-android/app/src/main/java/org/mozilla/focus/activity/EdgeToEdgeActivity.kt')
s=p.read_text(); old='is BrowserFragment -> persistentInsets.bottom'; assert old in s
p.write_text(s.replace(old,'is BrowserFragment -> 0'))
print('底部垫高已删除')
