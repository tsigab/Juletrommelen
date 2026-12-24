const assert = require("node:assert/strict");
const {execFileSync} = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const root = path.resolve(__dirname, "..");
const data = JSON.parse(execFileSync(process.env.PYTHON || "python3", ["-c", `
import json
from presentation import wheel_html, winner_celebration_html
from spin import create_spin_plan
from translations import LANGUAGES, TEXTS, translate
spins = []
for count in (1, 2, 7, 30):
    people = [dict(id=str(i), name="Person " + str(i), photo_path=None) for i in range(count)]
    for target in range(count):
        for velocity in (-0.04, -0.005, 0.005, 0.04):
            gesture = dict(rotation=1.2, velocity=velocity)
            plan = create_spin_plan(count, target, gesture, variation=0.5)
            spins.append(dict(count=count, target=target, plan=plan,
                html=wheel_html(people, str(target), 1, True, gesture, spin_plan=plan)))
people = [dict(id=str(i), name="Person " + str(i), photo_path=None) for i in range(3)]
locales = []
for language in LANGUAGES:
    title = translate("title_favourite", language)
    locales.append(dict(language=language, labels=TEXTS[language], title=title,
        empty=wheel_html([], language=language),
        idle=wheel_html(people, spin_key=1, language=language),
        stopped=wheel_html(people, "1", 1, language=language),
        card=winner_celebration_html("Øystein </script>", "", title, language=language)))
print(json.dumps(dict(spins=spins, locales=locales)))
`], {cwd: root, encoding: "utf8", env: {...process.env, PYTHONDONTWRITEBYTECODE: "1"}, maxBuffer: 8 * 1024 * 1024}));

function mount(html) {
    const messages = [], frames = [], rows = [], texts = [], handlers = {};
    let rowY = null;
    let clock = 0, highlights = 0, capture = null;
    const ctx = new Proxy({}, {
        get(target, key) {
            if (key in target) return target[key];
            if (key === "createLinearGradient") return () => ({addColorStop() {}});
            if (key === "fillRect") return () => {if (target.fillStyle === "#fef08a33") highlights++;};
            if (key === "translate") return (x, y) => {rowY = y;};
            if (key === "fillText") return text => {
                texts.push(text);
                if (text.startsWith("Person ")) rows.push({name: text, y: rowY});
            };
            return () => {};
        },
        set(target, key, value) {target[key] = value; return true;}
    });
    const canvas = {
        width: 760, height: 520, style: {}, getContext: () => ctx,
        getBoundingClientRect: () => ({left: 0, top: 0, width: 760, height: 520}),
        addEventListener: (type, fn) => {handlers[type] = fn;},
        setPointerCapture: id => {capture = id;},
        hasPointerCapture: id => capture === id,
        releasePointerCapture: id => {capture = null; handlers.lostpointercapture?.({pointerId: id});}
    };
    const status = {style: {}}, classes = new Set(), documentRoot = {};
    const wrap = {classList: {add: name => classes.add(name)}, getBoundingClientRect: () => ({height: 820})};
    vm.runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {
        document: {documentElement: documentRoot, getElementById: id => id === "wheel" ? canvas : id === "wrap" ? wrap : status},
        ResizeObserver: class {observe() {}}, Image: class {}, performance: {now: () => clock},
        requestAnimationFrame: fn => frames.push(fn),
        window: {parent: {postMessage: message => messages.push(message)}}
    });
    return {
        messages, frames, rows, texts, classes, status, documentRoot,
        get highlights() {return highlights;},
        point(type, angle, time, center = false) {
            clock = time;
            handlers[type]?.({
                pointerId: 1, isPrimary: true, button: 0,
                clientX: 380,
                clientY: 260 + 100 * angle, preventDefault() {}
            });
        }
    };
}

test("160 animations: correct winner, 1.8-3.5 second timing, no early reveal or highlight", () => {
    for (const entry of data.spins) {
        const w = mount(entry.html);
        assert.ok(entry.plan.duration >= 1800 && entry.plan.duration <= 3500);
        for (const fraction of [0, 0.25, 0.5, 0.75, 0.99999]) {
            w.frames.shift()(entry.plan.duration * fraction);
            assert.equal(w.messages.length, 0);
            assert.equal(w.highlights, 0);
        }
        w.frames.shift()(entry.plan.duration);
        assert.equal(w.frames.length, 0);
        assert.equal(w.messages[0].type, "wheel.complete");
        assert.equal(w.messages.length, 1);
        assert.equal(w.highlights, 1);
        assert.ok(w.classes.has("finished"));
        const centreRows = w.rows.filter(row => Math.abs(row.y - 260) < 1e-8);
        assert.ok(centreRows.length > 0);
        assert.equal(centreRows.at(-1).name, "Person " + entry.target);
    }
});

test("drag speed, direction, held releases, cancellation, and repeat-spin locking", () => {
    function gesture(points, center = false) {
        const w = mount(data.locales[0].idle);
        w.point("pointerdown", 0, 0);
        for (const [angle, time] of points.slice(0, -1)) w.point("pointermove", angle, time);
        const [angle, time] = points.at(-1);
        w.point("pointerup", angle, time, center);
        assert.equal(w.messages.length, 1);
        assert.equal(w.messages[0].type, "wheel.start");
        w.point("pointerdown", 2, time + 10);
        w.point("pointerup", 3, time + 20);
        assert.equal(w.messages.length, 1);
        return w.messages[0];
    }
    const gentle = gesture([[0.2, 60], [0.4, 100]]);
    const strong = gesture([[1, 20], [1.4, 30]]);
    assert.ok(strong.velocity > gentle.velocity);
    assert.equal(gesture([[1, 20], [1, 600]]).velocity, 0.0001);
    assert.equal(gesture([[1, 20], [1, 600]], true).velocity, 0.0001);
    assert.ok(gesture([[-1, 20], [-1.4, 30]]).velocity < 0);
    assert.ok(Math.abs(strong.velocity) <= 0.04);
    const click = mount(data.locales[0].idle);
    click.point("pointerdown", 0, 0);
    click.point("pointerup", 0, 20);
    assert.equal(click.messages.length, 0);
    for (const type of ["pointercancel", "lostpointercapture"]) {
        const w = mount(data.locales[0].idle);
        w.point("pointerdown", 0, 0);
        w.point("pointermove", 1, 20);
        w.point(type, 1, 30);
        assert.equal(w.messages.length, 0);
        w.point("pointerdown", 1, 40);
        w.point("pointerup", 2, 60);
        assert.equal(w.messages.length, 1);
    }
});

test("translated wheel states and compact winner avatars", () => {
    for (const entry of data.locales) {
        const empty = mount(entry.empty);
        assert.ok(empty.texts.includes(entry.labels.wheel_empty));
        assert.equal(empty.documentRoot.lang, entry.language);
        const idle = mount(entry.idle);
        assert.equal(idle.status.textContent, entry.labels.wheel_grab);
        idle.point("pointerdown", 0, 0);
        assert.equal(idle.status.textContent, entry.labels.wheel_dragging);
        idle.point("pointerup", 0, 10);
        assert.equal(idle.status.textContent, entry.labels.wheel_drag_further);
        const stopped = mount(entry.stopped);
        assert.equal(stopped.frames.length, 0);
        assert.equal(stopped.status.textContent, entry.labels.wheel_result);
        const nodes = {winnerName: {}, winnerTitle: {}, winnerPhoto: {style: {}}};
        const document = {documentElement: {}, getElementById: id => nodes[id]};
        vm.runInNewContext(entry.card.match(/<script>([\s\S]*?)<\/script>/)[1], {document});
        assert.equal(nodes.winnerName.textContent, "Øystein </script>");
        assert.equal(nodes.winnerTitle.textContent, "🏆 " + entry.title + " 🏆");
        assert.equal(nodes.winnerPhoto.textContent, "Ø");
        assert.equal(document.documentElement.lang, entry.language);
    }
});

test("bridge resizes without restarting and rejects stale/unrelated events", () => {
    const html = fs.readFileSync(path.join(root, "wheel_component/index.html"), "utf8");
    const messages = [], loads = [], child = {};
    const wheel = {contentWindow: child, style: {}, set srcdoc(value) {loads.push(value);}};
    const parent = {postMessage: message => messages.push(message)};
    let receive;
    vm.runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {
        document: {getElementById: () => wheel},
        window: {parent, addEventListener: (_, fn) => {receive = fn;}}
    });
    assert.equal(messages[0].type, "streamlit:componentReady");
    const render = () => receive({
        source: parent,
        data: {type: "streamlit:render", args: {html: data.locales[0].idle, spin_key: 1, title: "Julehjul"}}
    });
    render(); render();
    assert.equal(loads.length, 1);
    assert.equal(wheel.title, "Julehjul");
    receive({source: child, data: {type: "wheel.resize", spinKey: 1, height: 410}});
    assert.equal(wheel.style.height, "410px");
    render();
    assert.equal(messages.at(-1).height, 410);
    const count = messages.length;
    for (const event of [
        {source: child, data: {type: "wheel.resize", spinKey: 0, height: 500}},
        {source: {}, data: {type: "wheel.complete", spinKey: 1}},
        {source: child, data: {type: "wheel.resize", spinKey: 1, height: NaN}},
        {source: child, data: null}
    ]) receive(event);
    assert.equal(messages.length, count);
    receive({source: child, data: {type: "wheel.resize", spinKey: 1, height: 5000}});
    assert.equal(messages.at(-1).height, 1000);
    assert.equal(messages.filter(m => m.type === "streamlit:setComponentValue").length, 0);
    receive({source: child, data: {type: "wheel.start", spinKey: 1, rotation: 1.2, velocity: 0.02}});
    assert.equal(messages.at(-1).value.type, "wheel.start");
    receive({source: child, data: {type: "wheel.complete", spinKey: 1}});
    assert.equal(messages.at(-1).value.type, "wheel.complete");
});
