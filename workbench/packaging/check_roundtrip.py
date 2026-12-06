"""Run on each unpacked platform. Use private originals outside the package."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from PIL import Image


def mcp_tool_result(response, operation):
    if "error" in response:
        raise RuntimeError(f"{operation}: {response['error']}")
    result = response["result"]
    if result.get("isError") or "structuredContent" not in result:
        reason = " ".join(item["text"] for item in result.get("content", []) if "text" in item)
        raise RuntimeError(f"{operation}: {reason or 'missing tool result'}")
    return result["structuredContent"]


def check(binary, root, originals, asset):
    common = ["--recipe", str(root)]
    for f in originals:
        common += ["--original", str(f)]
    def cli(op, *args, base=common):
        p = subprocess.run([str(binary), op, *base, *map(str,args)], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(p.stderr)
        return json.loads(p.stdout)
    info = cli("inspect")
    assert info["verified"]
    entry = next((item for item in info["assets"] if item["id"] == asset), None)
    if entry is None or not entry["supported"] or entry["access"] != "editable":
        raise ValueError(f"{asset!r} needs an editable mapping for this original and worker "
                         "to run the import/rebuild test.")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder).resolve()
        src, edited = out/"base.png", out/"edited.png"
        cli("export","--asset",asset,"--file",src)
        cli("build","--edit",f"{asset}={src}","--output",out/"noop.nxc")
        assert (out/"noop.nxc").read_bytes() == root.with_suffix(".nxc").read_bytes(), "Unchanged import altered the patch"
        with Image.open(src) as im:
            px = im.getpixel((0,0))
            im.putpixel((0,0), (px+1)%16 if im.mode=="P" else (0 if px else 255))
            im.save(edited)
        common_obj = {"recipe": str(root), "originals": list(map(str, originals))}
        args = dict(common_obj, asset=asset, file=str(edited))
        messages = [
            {"id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","clientInfo":{"name":"acceptance","version":"1"},"capabilities":{}}},
            {"method":"notifications/initialized"},
            {"id":2,"method":"tools/list"},
            {"id":3,"method":"tools/call","params":{"name":"preview_import","arguments":args}},
            {"id":4,"method":"tools/call","params":{"name":"build","arguments":dict(common_obj,edits={asset:str(edited)},output=str(out/"mcp.nxc"))}},
        ]
        proc = subprocess.run([str(binary),"mcp"],input="".join(json.dumps(dict(q,jsonrpc="2.0"))+"\n" for q in messages),capture_output=True,text=True,check=True)
        replies = {r["id"]: r for r in map(json.loads, proc.stdout.splitlines())}
        init, listing = replies[1]["result"], replies[2]["result"]
        preview = mcp_tool_result(replies[3], "preview_import")
        built = mcp_tool_result(replies[4], "build")
        assert init["serverInfo"]["name"] == "nxc-workbench" and len(listing["tools"]) == 6
        assert preview["changed_bytes"] == 1,preview
        assert built["patch"] == str(out/"mcp.nxc"),built
        cli("build","--edit",f"{asset}={edited}","--output",out/"cli.nxc")
        assert (out/"mcp.nxc").read_bytes() == (out/"cli.nxc").read_bytes()
        assert (out/"cli.nxcr").read_bytes()==root.read_bytes()
        base = common.copy()
        base[1] = str(out/"cli.nxcr")
        cli("export","--asset",asset,"--file",out/"returned.png",base=base)
        with Image.open(edited) as desired, Image.open(out/"returned.png") as result:
            assert desired.tobytes()==result.tobytes()
        print(f'{info["title"]}: {len(info["assets"])} assets, CLI and MCP rebuilt the same patch; re-export matched.')
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("binary",type=Path);p.add_argument("recipe",type=Path);p.add_argument("asset");p.add_argument("originals",type=Path,nargs="+")
    a=p.parse_args()
    check(a.binary.resolve(),a.recipe.resolve(),[f.resolve() for f in a.originals],a.asset)
