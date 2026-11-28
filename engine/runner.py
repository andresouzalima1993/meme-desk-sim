"""Long-running loop for GitHub Actions. Every minute: marks/entries; every 5 min: full cycle; every 10 min: build + commit + push.
Paper simulation only: no wallets, keys or orders anywhere."""
import sys, time, subprocess, traceback, importlib
import desk
import sitebuild

def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=desk.ROOT)
    if r.returncode:
        print("cmd failed:", cmd, r.stderr[-400:], flush=True)
    return r.returncode == 0

def publish():
    try:
        sitebuild.build()
    except Exception:
        traceback.print_exc()
    sh("git add data docs")
    if subprocess.run("git diff --cached --quiet", shell=True, cwd=desk.ROOT).returncode == 0:
        return
    sh(f'git commit -q -m "desk cycle {time.strftime("%Y-%m-%d %H:%M", time.gmtime())} UTC [skip ci]"')
    for i in range(4):
        if sh("git pull -q --rebase -X ours origin main") and sh("git push -q origin HEAD:main"):
            print("pushed", flush=True); return
        time.sleep(8 * (i + 1))

def main(minutes):
    deadline = time.time() + minutes * 60
    last_pub = 0
    while time.time() < deadline:
        t0 = time.time()
        try:
            desk.tick()
        except Exception:
            traceback.print_exc()
        if time.time() - last_pub >= 600:
            publish(); last_pub = time.time()
        time.sleep(max(5, 60 - (time.time() - t0)))
    publish()
    print("deadline reached, handing over", flush=True)

if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 330)
