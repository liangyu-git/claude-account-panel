#!/usr/bin/env python3
"""Prepare local assets and a pinned cask. Never publishes or changes a tap."""
import hashlib
from pathlib import Path
import json
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    app=ROOT/"build/Claude Account Panel.app"
    info=json.loads(subprocess.check_output(["/usr/bin/plutil","-convert","json","-o","-",str(app/"Contents/Info.plist")]))
    version=info["CFBundleShortVersionString"]
    destination=ROOT/"dist"; destination.mkdir(exist_ok=True)
    stem="claude-account-panel-"+version+"-macos-arm64"
    archive=destination/(stem+".zip"); image=destination/(stem+".dmg")
    subprocess.run(["/usr/bin/codesign","--verify","--deep","--strict",str(app)],check=True)
    subprocess.run(["/usr/bin/ditto","-c","-k","--sequesterRsrc","--keepParent",str(app),str(archive)],check=True)
    with tempfile.TemporaryDirectory(prefix="cap-release-") as d:
        stage=Path(d)/"image"; stage.mkdir()
        shutil.copytree(app,stage/app.name)
        (stage/"Applications").symlink_to("/Applications")
        subprocess.run(["/usr/bin/hdiutil","create","-quiet","-ov","-format","UDZO","-volname","Claude Account Panel","-srcfolder",str(stage),str(image)],check=True)
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    cask=(ROOT/"packaging/homebrew/claude-account-panel.rb.template").read_text().replace("@VERSION@",version).replace("@SHA256@",sha(image))
    (destination/"claude-account-panel.rb").write_text(cask)
    assets=(archive,image,destination/"claude-account-panel.rb")
    (destination/"SHA256SUMS").write_text("".join(sha(p)+"  "+p.name+"\n" for p in assets))
    print("Prepared local assets in dist/. No release or tap was changed.")


if __name__=="__main__":main()
