"""Compatibility file-copy helpers using the same safe implementation as the UI."""
from pathlib import Path
from .safety import walk_files,digest,fingerprint,no_links
from .manifest import InstallerEntry
INSTALLER_EXTENSIONS={'.exe','.msi'}

def find_installers(source_folders):
    return sorted({path for folder in source_folders for path in walk_files(Path(folder)) if path.suffix.lower() in INSTALLER_EXTENSIONS})

def _sha256_of(path):return digest(path)

def copy_installers(source_folders,installers_dir,log,progress=None):
    from backend.engine import copy_checked
    directory=no_links(Path(installers_dir));directory.mkdir(parents=True,exist_ok=True)
    for source in source_folders:
        if directory.is_relative_to(no_links(source)):raise ValueError('Папка копии не должна находиться внутри источника.')
    files=find_installers(source_folders);entries=[];seen=set()
    for index,source in enumerate(files,1):
        sha=digest(source)
        if sha in seen:continue
        target=directory/(sha[:16]+'_'+source.stem[:100]+source.suffix.lower())
        copy_checked(source,target,{'sha256':sha,'stat':fingerprint(source)},lambda:None)
        seen.add(sha);entries.append(InstallerEntry(str(source),str(target.relative_to(directory.parent)),target.stat().st_size,sha))
        if progress:progress(index,len(files),source.name)
    return entries
