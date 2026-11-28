"""Long-running loop for GitHub Actions (paper simulation only: no wallets, keys or orders).
Every minute: positions/entries. Every 5 min: full SEARCH->RISK->JUDGE cycle and data commit to main.
Every 10 min: site build pushed to the gh-pages branch (Pages source). SIGTERM/SIGINT (cancel, timeout): save + push first."""
import sys, time, signal, subprocess, traceback
import desk
import sitebuild

ROOT = desk.ROOT


def sh(cmd, env=None):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=ROOT, env=env)
    if r.returncode:
        print("cmd failed:", cmd, r.stderr[-400:], flush=True)
    return r


def save_data(msg="desk data"):
    sh("git add data")
    if sh("git diff --cached --quiet").returncode == 0:
        return
    sh(f'git commit -q -m "{msg} {time.strftime("%Y-%m-%d %H:%M", time.gmtime())} UTC [skip ci]"')
    for i in range(4):
        if sh("git pull -q --rebase origin main").returncode == 0 and sh("git push -q origin HEAD:main").returncode == 0:
            print("data pushed", flush=True)
            return
        time.sleep(5 * (i + 1))


def publish_site():
    try:
        sitebuild.build()
    except Exception:
        traceback.print_exc()
        return
    import os
    env = dict(os.environ, GIT_INDEX_FILE=os.path.join(ROOT, ".git", "pages-index"))
    sh("rm -f .git/pages-index", env)
    sh("git --work-tree=docs add -A .", env)
    tree = sh("git write-tree", env).stdout.strip()
    if not tree:
        return
    c = sh(f'git commit-tree {tree} -m "site {time.strftime("%Y-%m-%d %H:%M", time.gmtime())} UTC"').stdout.strip()
    if c and sh(f"git push -q -f origin {c}:refs/heads/gh-pages").returncode == 0:
        print("site published", flush=True)


def on_signal(signum, frame):
    print(f"signal {signum}: saving state before exit", flush=True)
    save_data("desk data (shutdown)")
    sys.exit(0)


def main(minutes):
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    deadline = time.time() + minutes * 60
    last_site, last_data = 0, 0
    while time.time() < deadline:
        t0 = time.time()
        try:
            s = desk.tick()
        except Exception:
            traceback.print_exc()
        if time.time() - last_data >= 290:
            save_data(); last_data = time.time()
        if time.time() - last_site >= 590:
            publish_site(); last_site = time.time()
        time.sleep(max(5, 60 - (time.time() - t0)))
    save_data(); publish_site()
    print("deadline reached, handing over", flush=True)


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 330)
