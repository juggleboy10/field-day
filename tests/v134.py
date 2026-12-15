"""v134: two friends starting a pickleball game, the teddy bear's jump, and free play at the Senior Center.

Two players (pA and pB, through the fake room):
  - pA plays the bots; pB grabs the doubles partner paddle: doubles, a fresh 0-0 game, and no one can serve for 3 s
    (the scoreboard counts down on both devices; the bot server waits too)
  - singles / doubles can be switched at 0-0 with both of them on: pB (the partner) moves to the other end, so it's
    1 on 1 across the net, with pB's paddle still in hand
  - a point in, singles / doubles waits; New game (pressed twice, since people are playing) starts over at 0-0 for both
  - pB jumps: pA's copy of pB's teddy bear jumps too
One player:
  - off the court you walk about 1.75 times as fast as in a game
  - at the Senior Center: two volleyballs on each sand court; a bump sends one up, the net stops a ball thrown into it
  - a bat from the rack by home plate: the machine pitches after 3 beeps; a browser swing hits it out to the field
  - no errors

    THREE_JS=/path/to/three.min.js python3 tests/v134.py
"""
import os, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from multiplayer import FAKE_ROOM, free_port  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
THREE_JS = os.environ.get("THREE_JS")
fails = []
def check(name, ok, extra=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  [{extra}]" if extra and not ok else ""))
    if not ok: fails.append(name)


def main():
    port = free_port()
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--use-gl=swiftshader", "--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 800, "height": 500})
            ctx.add_init_script(FAKE_ROOM)
            if THREE_JS:
                ctx.route("**/three.min.js", lambda r: r.fulfill(path=THREE_JS, content_type="application/javascript"))
            for pat in ("**/fonts.googleapis.com/**", "**/fonts.gstatic.com/**", "**/cdn.jsdelivr.net/**", "**/records.php*", "**/photos.php*"):
                ctx.route(pat, lambda r: r.abort())
            errors, pages = [], {}
            for who in ("pA", "pB"):
                pg = ctx.new_page()
                pg.on("pageerror", lambda e, who=who: errors.append(f"{who}: {e}"))
                pg.goto(f"http://127.0.0.1:{port}/index.html?test&peer={who}")
                pg.wait_for_function("() => window.__fd && !document.querySelector('#btn-flat').disabled", timeout=30000)
                pages[who] = pg
            A, B = pages["pA"], pages["pB"]
            for pg in (A, B):
                pg.locator("#btn-flat").click()
            i = A.evaluate("LEVEL_META.findIndex((m) => m.id === 'pickleball')")
            for pg in (A, B):
                pg.evaluate(f"() => window.__fd.switchLevel({i})")
            time.sleep(3)
            I, PB = f"window.__fd.LEVELS[{i}].pb.internals", f"window.__fd.LEVELS[{i}].pb"

            def grab(pg, k, dz):
                pg.evaluate(f"() => {{ const fd = window.__fd, t = {I}.paddles[{k}]; fd.dolly.position.set(t.rackPos.x, 0, t.rackPos.z + {dz}); }}")
                time.sleep(0.6); pg.keyboard.press("KeyE"); time.sleep(0.8)

            # ---- pA plays the bots a while, then pB joins as a doubles partner
            grab(A, 0, 0.6)
            A.evaluate(f"() => {{ {PB}.score = [3, 1]; {PB}.ver += 3; }}"); time.sleep(0.6)
            grab(B, 1, -0.6)
            time.sleep(1.0)
            st = lambda pg: pg.evaluate(f"() => ({{ dbl: {PB}.dbl, score: {PB}.score, slots: {I}.slots(), mine: {PB}.mySlot, ph: {PB}.ph, left: Math.round({PB}.readyAt - performance.now()), canServe: {I}.hittable({PB}.server, {I}.serverSlot()) }})")
            sa, sb = st(A), st(B)
            print("  pB joins as partner. pA:", sa, " pB:", sb)
            check("a friend joining starts a fresh doubles game at 0-0 on both devices", sa["dbl"] and sb["dbl"] and sa["score"] == [0, 0] and sb["score"] == [0, 0] and sa["slots"][:2] == ["pA", "pB"], (sa, sb))
            check("and a 3, 2, 1 first: no one can serve yet, on either device", 0 < sa["left"] <= 3000 and 0 < sb["left"] <= 3000 and not sa["canServe"] and not sb["canServe"], (sa, sb))
            time.sleep(3.2)
            check("after the countdown the server can serve", A.evaluate(f"{I}.hittable({PB}.server, {I}.serverSlot())"))

            # ---- switch to singles at 0-0: pB moves across the net
            A.evaluate(f"() => {I}.setDoubles(false)")
            time.sleep(1.5)
            sa, sb = st(A), st(B)
            xb = B.evaluate("window.__fd.dolly.position.x")
            held = B.evaluate(f"!!{I}.paddles.find((t) => t.held && t.held.peer === 'pB')")
            print("  singles: pA:", sa, " pB:", sb, " pB x:", round(xb, 2))
            check("at 0-0 they can switch to singles with both of them on", not sa["dbl"] and not sb["dbl"], (sa, sb))
            check("pB, the partner, is now at the other end: 1 on 1 across the net, paddle in hand", sb["mine"] == 2 and sa["slots"] == ["pA", None, "pB", None] and xb > 0 and held, (sa, sb, xb, held))

            # ---- a point in: the switch waits; New game twice starts over
            time.sleep(3.3)
            A.evaluate(f"() => {{ {PB}.score = [2, 1]; {PB}.ver += 3; }}"); time.sleep(1.0)
            A.evaluate(f"() => {I}.setDoubles(true)"); time.sleep(0.3)
            check("a point in, singles / doubles waits", not A.evaluate(f"{PB}.dbl"))
            A.evaluate(f"() => {I}.newGamePress()"); time.sleep(0.3)
            once = A.evaluate(f"{PB}.score")
            A.evaluate(f"() => {I}.newGamePress()"); time.sleep(1.2)
            sa, sb = st(A), st(B)
            print("  New game: after one press", once, "after two, pA:", sa, " pB:", sb)
            check("New game asks first when people are playing, then starts over at 0-0 for both, with a countdown", once == [2, 1] and sa["score"] == [0, 0] and sb["score"] == [0, 0] and sb["left"] > 0, (once, sa, sb))
            for pg in (A, B):
                pg.keyboard.press("KeyE")
            time.sleep(0.6)

            # ---- the teddy bear jumps on friends' screens
            B.evaluate("() => { const s = prefs.skee && typeof prefs.skee === 'object' ? prefs.skee : (prefs.skee = { tickets: 0, owned: [] }); if (!Array.isArray(s.owned)) s.owned = []; s.owned.push('bear'); PRIZE_FX.setOn('bear', true); }")
            B.evaluate("() => window.__fd.dolly.position.set(-6, 0, 10)"); time.sleep(1.2)
            bearY = lambda: A.evaluate("() => { const o = PRIZE_FX.theirs.get('pB'); return o && o.bear ? +o.bear.g.position.y.toFixed(3) : null; }")
            y0 = bearY()
            B.evaluate("() => { window.__fd.dolly.position.y = 0.6; }"); time.sleep(1.0)
            y1 = bearY()
            B.evaluate("() => { window.__fd.dolly.position.y = 0; }"); time.sleep(1.0)
            y2 = bearY()
            print("  pB's bear on pA's screen, standing / pB up 0.6 m / back down:", y0, y1, y2)
            check("pB jumps, and pB's bear jumps on pA's screen too", y0 is not None and y0 < 0.05 and y1 > 0.4 and y2 < 0.05, (y0, y1, y2))

            # ---- one player from here: walking speed
            ws = A.evaluate(f"window.__fd.LEVELS[{i}].walkSpeed")
            check("off the court you walk about 1.75 times the in-game pace (5.25 vs 3)", abs(ws - 5.25) < 0.01, ws)

            # ---- the Senior Center: volleyball
            A.evaluate(f"() => {I}.setPark({I}.SENIOR)"); time.sleep(1.0)
            vb = A.evaluate(f"""() => {{ const P = {I}.PARKS[{I}.SENIOR]; return {{ n: P.balls.filter((b) => b.kind === 'vb').length, nb: P.balls.filter((b) => b.kind === 'base').length, vis: P.balls.every((b) => b.mesh.visible), bats: {I}.bats.length, field: {I}.FIELD.visible }}; }}""")
            print("  Senior Center:", vb)
            check("four volleyballs (two a sand court), six baseballs, two bats, the field's rack and machine out", vb["n"] == 4 and vb["nb"] == 6 and vb["vis"] and vb["bats"] == 2 and vb["field"], vb)
            bump = A.evaluate(f"""(async () => {{ const I = {I}, P = I.PARKS[I.SENIOR], b = P.balls.find((x) => x.kind === 'vb'), fd = window.__fd;
              b.pos.set(b.slot.x, 1.2, b.slot.z); b.prev.copy(b.pos); b.vel.set(0, -1, 0); b.sleeping = false; b.owner = fd.state.myPeer; b.cool = 0;
              I.vbTouch(b, new V3(0, 6, 1), performance.now()); let top = 0;
              for (let k = 0; k < 30; k++) {{ await new Promise((r) => setTimeout(r, 50)); top = Math.max(top, b.pos.y); }}
              return {{ top }}; }})()""")
            check("a bump sends the volleyball up (floaty: well over 2.5 m)", bump["top"] > 2.5, bump)
            net = A.evaluate(f"""(async () => {{ const I = {I}, P = I.PARKS[I.SENIOR], b = P.balls.filter((x) => x.kind === 'vb')[1], fd = window.__fd, [nx, nz] = I.netsW(P)[0];
              b.pos.set(nx, 1.9, nz - 2); b.prev.copy(b.pos); b.vel.set(0, 0.5, 8); b.sleeping = false; b.owner = fd.state.myPeer; b.held = null;
              await new Promise((r) => setTimeout(r, 900)); return {{ z: b.pos.z - nz }}; }})()""")
            check("a ball thrown into the net stays on its own side", net["z"] < 0, net)

            # ---- batting
            A.evaluate(f"""() => {{ const I = {I}, t = I.bats[0], fd = window.__fd; fd.dolly.position.set(t.rackPos.x, 0, t.rackPos.z); }}""")
            time.sleep(0.4)
            A.evaluate(f"""() => {{ const I = {I}, t = I.bats[0], fd = window.__fd; grabTool(t, 'right'); fd.state.held = {{ kind: 'tool', obj: t }}; fd.LEVELS[{i}].onToolGrab(t); }}""")
            time.sleep(0.5)
            bat = A.evaluate(f"{I}.amBatting()")
            check("grab a bat and you're in the box by home plate, batting", bat)
            # wait for the pitch, swing as it comes
            # the machine pitches (3 beeps after you step in)
            pitched = A.evaluate(f"""(async () => {{ const I = {I}, P = I.PARKS[I.SENIOR], t0 = performance.now();
              while (performance.now() - t0 < 6000) {{ const b = P.balls.find((x) => x.kind === 'base' && x.data.pitched && !x.sleeping); if (b) return Math.hypot(b.vel.x, b.vel.z); await new Promise((r) => setTimeout(r, 20)); }}
              return 0; }})()""")
            check("the machine pitches after the beeps (about 19 m/s)", 17 < pitched < 21, pitched)
            A.evaluate(f"() => {{ {I}.machine.next = performance.now() + 1e6; }}")   # (no more pitches while we swing)
            time.sleep(1.5)
            # a browser swing: a ball held still over the plate at the bat's height goes out into the field
            # (the test browser's frames are too slow to time a swing at a live pitch)
            hit = A.evaluate(f"""(async () => {{ const I = {I}, P = I.PARKS[I.SENIOR], fd = window.__fd, Lv = fd.LEVELS[{i}];
              const b = P.balls.find((x) => x.kind === 'base'), h = I.homeW(P, new V3());
              I.fieldW(P, -0.13, 0.86, 0.12, b.pos); b.prev.copy(b.pos); b.vel.set(0, 0, 0); b.gs = 0; b.sleeping = false; b.held = null; b.data = {{}}; b.cool = 0; b.v += 5; b.owner = fd.state.myPeer;
              const sw0 = I.amBatting(), held = fd.state.held && fd.state.held.obj === I.bats[0];
              Lv.deskSwing(performance.now());
              await new Promise((r) => setTimeout(r, 150)); const mid = [b.pos.distanceTo(h), I.bats[0].noHit, sw0, held];
              await new Promise((r) => setTimeout(r, 550)); b.gs = undefined;
              await new Promise((r) => setTimeout(r, 2500));
              return {{ pitched: true, batted: !!b.data.batted, d: Math.hypot(b.pos.x - h.x, b.pos.z - h.z), mid }}; }})()""")
            print("  the pitch and swing:", hit)
            check("a browser swing hits it out into the field", hit.get("pitched") and hit.get("batted") and hit.get("d", 0) > 10, hit)

            if errors:
                check("no page errors", False, "; ".join(errors[:4]))
            else:
                check("no page errors", True)
            browser.close()
    finally:
        server.terminate()
    if fails:
        print("FAILED:", len(fails)); sys.exit(1)
    print("PASS")


if __name__ == "__main__":
    main()
