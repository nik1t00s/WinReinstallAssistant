const { spawnSync } = require("node:child_process");
const path = require("node:path");
const root = path.resolve(__dirname, "..");
const python = path.join(root, ".build-env/Scripts/python.exe");
const result = spawnSync(
  python,
  [
    "-m",
    "PyInstaller",
    "--noconfirm",
    "--name",
    "winreinstall-backend",
    "--onedir",
    "--console",
    "--paths",
    root,
    "--distpath",
    path.join(root, "build/backend"),
    "--workpath",
    path.join(root, "build/pyinstaller"),
    "--specpath",
    path.join(root, "build"),
    "backend/worker.py",
  ],
  { cwd: root, stdio: "inherit", windowsHide: true },
);
if (result.error) throw result.error;
process.exitCode = result.status || 0;

if(result.status===0){
  const fs=require('node:fs');
  const location=path.join(process.env.ProgramFiles||'C:/Program Files','7-Zip');
  for(const name of ['7z.exe','7z.dll','License.txt'])fs.copyFileSync(path.join(location,name),path.join(root,'build/backend/winreinstall-backend',name));
}
