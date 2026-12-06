Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = "C:\Users\xiaomai\sases"
sh.Run """C:\Users\xiaomai\sases\venv312\Scripts\pythonw.exe"" ""C:\Users\xiaomai\sases\scripts\run_forever.py""", 0, False
WScript.Sleep 1200
sh.Run """C:\Users\xiaomai\sases\venv312\Scripts\pythonw.exe"" ""C:\Users\xiaomai\sases\launcher\launcher.py""", 0, False