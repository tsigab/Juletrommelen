import base64
import json
import mimetypes
from pathlib import Path

from spin import MAX_RELEASE_SPEED, create_spin_plan
from translations import translate


COLORS = ["#B91C1C", "#166534", "#D97706", "#1D4ED8", "#7E22CE", "#0F766E", "#BE123C", "#4D7C0F"]

APP_STYLES = """
<style>
.stApp {background: linear-gradient(145deg,#fffdf5 0%,#f0fdf4 55%,#fef2f2 100%);}
h1,h2,h3 {color:#14532d;}
div.stButton > button[kind="primary"] {background:#b91c1c;color:white;border:0;font-weight:800;}
</style>
"""


def image_data_uri(path):
    if not path or not Path(path).is_file():
        return ""
    mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def wheel_html(participants, target_id=None, spin_key=0, animate=False, gesture=None, language="en", spin_plan=None):
    items = [
        {"id": p["id"], "name": p["name"], "photo": image_data_uri(p["photo_path"])}
        for p in participants
    ]
    target_index = next((i for i, p in enumerate(items) if p["id"] == target_id), -1)
    payload = json.dumps(items).replace("</", "<\\/")
    target = target_index if target_index >= 0 else "null"
    should_animate = "true" if animate and target_index >= 0 else "false"
    if animate and target_index >= 0 and spin_plan is None:
        spin_plan = create_spin_plan(len(items), target_index, gesture)
    labels = {
        key: translate(key, language)
        for key in (
            "wheel_empty", "wheel_result", "wheel_grab", "wheel_dragging",
            "wheel_drag_further", "wheel_starting",
        )
    }
    return f"""
    <div id="wrap">
      <canvas id="wheel" width="760" height="520" aria-label="{translate('wheel_title', language)}"></canvas>
      <div id="status">{translate('wheel_animating' if animate else 'wheel_ready', language)}</div>
    </div>
    <style>
      html,body{{margin:0;padding:0;background:transparent;font-family:Arial,sans-serif;color:#f8fafc;}}
      #wrap{{width:min(100%,760px);margin:0 auto;text-align:center;position:relative;padding-top:18px;}}
      canvas{{width:100%;height:auto;display:block;filter:drop-shadow(0 10px 12px #14532d26);}}
      #wrap.finished canvas{{filter:drop-shadow(0 0 16px #eab30866);}}
      #status{{font-size:15px;line-height:1.5;font-weight:700;margin:8px 12px 0;padding:10px 16px;
        color:#166534;background:#f0fdf4;border:1px solid #bbf7d0;border-radius:16px;}}
    </style>
    <script>
    (() => {{
      document.documentElement.lang = {json.dumps(language)};
      const labels = {json.dumps(labels)};
      const people = {payload};
      const targetIndex = {target};
      const animate = {should_animate};
      const spinKey = {json.dumps(spin_key)};
      const gesture = {json.dumps(gesture)};
      const spinPlan = {json.dumps(spin_plan)};
      const wrap = document.getElementById('wrap');
      const resizeObserver = new ResizeObserver(() => {{
        window.parent.postMessage({{type: 'wheel.resize', spinKey,
          height: Math.ceil(wrap.getBoundingClientRect().height)+12}}, '*');
      }});
      resizeObserver.observe(wrap);
      const canvas = document.getElementById('wheel');
      const ctx = canvas.getContext('2d');
      const size = canvas.width, cx=size/2, cy=canvas.height/2, radius=200;
      const left = 104, width = 552;
      const nameColors = ['#7A263A','#14532D','#67441C','#334E68','#62426B','#1E5B57'];
      const slotCount = Math.max(12, people.length);
      const slotAngle = Math.PI*2/slotCount;
      const rowHeight = 2*radius*Math.sin(slotAngle/2);
      const status = document.getElementById('status');
      let rotation = spinPlan ? spinPlan.rotation : gesture ? gesture.rotation : 0;
      let locked = animate || targetIndex !== null;
      let settled = !animate && targetIndex !== null;
      const images = people.map(p => {{
        if (!p.photo) return null;
        const img = new Image();
        img.onload = () => draw(rotation);
        img.src = p.photo;
        return img;
      }});
      function draw(angle) {{
        ctx.clearRect(0,0,size,canvas.height);
        const metal=ctx.createLinearGradient(0,cy-radius,0,cy+radius);
        metal.addColorStop(0,'#475569');metal.addColorStop(.25,'#f8fafc');
        metal.addColorStop(.5,'#94a3b8');metal.addColorStop(.75,'#e2e8f0');metal.addColorStop(1,'#334155');
        for (const x of [left,width+left]) {{
          ctx.beginPath();ctx.ellipse(x,cy,34,radius+14,0,0,Math.PI*2);
          ctx.fillStyle=metal;ctx.fill();ctx.strokeStyle='#cbd5e1';ctx.lineWidth=3;ctx.stroke();
        }}
        ctx.fillStyle='#fff';ctx.fillRect(left,cy-radius,width,radius*2);
        if (!people.length) {{
          ctx.fillStyle='#475569';ctx.font='bold 28px Arial';ctx.textAlign='center';ctx.fillText(labels.wheel_empty,cx,cy);
        }} else {{
          // Repeat the participant list on a curved surface; the chosen row reaches theta=0.
          const phase=angle*people.length/(Math.PI*2);
          const centre=Math.floor(-phase-.5);
          for(let k=centre-Math.ceil(slotCount/4)-1;k<=centre+Math.ceil(slotCount/4)+1;k++) {{
            const theta=(k+.5+phase)*slotAngle;
            if(Math.abs(theta)>=Math.PI/2) continue;
            const i=((k%people.length)+people.length)%people.length, p=people[i];
            const top=cy+radius*Math.sin(Math.max(-Math.PI/2,theta-slotAngle/2));
            const bottom=cy+radius*Math.sin(Math.min(Math.PI/2,theta+slotAngle/2));
            const depth=Math.cos(theta), y=cy+radius*Math.sin(theta);
            const nameColor=nameColors[i%nameColors.length];
            ctx.strokeStyle='#e2e8f0';ctx.lineWidth=1;ctx.strokeRect(left,top,width,bottom-top);
            ctx.save();ctx.translate(cx,y);ctx.scale(1,depth);
            const photoR=Math.min(32,rowHeight*.34), photoX=-width*.34;
            const img=images[i];
            ctx.beginPath();ctx.arc(photoX,0,photoR,0,Math.PI*2);ctx.fillStyle='#fff';ctx.fill();
            if(img && img.complete && img.naturalWidth) {{
              ctx.save();ctx.clip();
              const scale=Math.max(photoR*2/img.width,photoR*2/img.height);
              ctx.drawImage(img,photoX-img.width*scale/2,-img.height*scale/2,img.width*scale,img.height*scale);
              ctx.restore();
            }} else {{
              ctx.fillStyle=nameColor;ctx.font=`bold ${{photoR}}px Arial`;ctx.textAlign='center';ctx.textBaseline='middle';
              ctx.fillText((p.name||'?').trim().charAt(0).toUpperCase(),photoX,0);
            }}
            ctx.fillStyle=nameColor;ctx.font=`bold ${{Math.min(30,rowHeight*.34)}}px Arial`;
            ctx.textAlign='left';ctx.textBaseline='middle';
            ctx.fillText(p.name,-width*.22,0,width*.67);
            ctx.restore();
            if(settled && i===targetIndex && Math.abs(theta)<.001) {{
              ctx.fillStyle='#fef08a33';ctx.fillRect(left,top,width,bottom-top);
            }}
          }}
        }}
        const shade=ctx.createLinearGradient(0,cy-radius,0,cy+radius);
        shade.addColorStop(0,'#0f172a18');shade.addColorStop(.4,'#0f172a00');
        shade.addColorStop(.6,'#0f172a00');shade.addColorStop(1,'#0f172a18');
        ctx.fillStyle=shade;ctx.fillRect(left,cy-radius,width,radius*2);
        ctx.strokeStyle=settled?'#fde047':'#eab308';ctx.lineWidth=4;
        ctx.strokeRect(left-3,cy-rowHeight/2,width+6,rowHeight);
        for(const side of [-1,1]) {{
          const x=cx+side*(width/2+27);
          ctx.beginPath();ctx.moveTo(x,cy-13);ctx.lineTo(x-side*18,cy);ctx.lineTo(x,cy+13);
          ctx.closePath();ctx.fillStyle='#facc15';ctx.fill();
        }}
      }}
      if (!animate && targetIndex !== null) {{
        rotation = -(targetIndex+0.5)*Math.PI*2/people.length;
        status.textContent=labels.wheel_result;
        wrap.classList.add('finished');
      }}
      draw(rotation);
      if (!locked && people.length) {{
        canvas.style.cursor = 'grab';
        canvas.style.touchAction = 'none';
        status.textContent = labels.wheel_grab;
        let drag = null;
        function position(event) {{
          const rect = canvas.getBoundingClientRect();
          const x = (event.clientX-rect.left)*size/rect.width-cx;
          const y = (event.clientY-rect.top)*canvas.height/rect.height-cy;
          return {{y, inside: Math.abs(x)<=276 && Math.abs(y)<=radius}};
        }}
        canvas.addEventListener('pointerdown', event => {{
          if (locked || drag || !event.isPrimary || event.button !== 0) return;
          const point = position(event);
          if (!point.inside) return;
          event.preventDefault();
          drag = {{id: event.pointerId, y: point.y, rotation,
                   samples: [{{time: performance.now(), rotation}}]}};
          canvas.setPointerCapture(event.pointerId);
          canvas.style.cursor = 'grabbing';
          status.textContent = labels.wheel_dragging;
        }});
        function move(event) {{
          if (!drag || event.pointerId !== drag.id) return;
          event.preventDefault();
          const point = position(event);
          const delta = (point.y-drag.y)/radius*slotCount/people.length;
          const now = performance.now();
          rotation += delta;
          drag.y = point.y;
          drag.samples = drag.samples.filter(sample => sample.time >= now-120);
          drag.samples.push({{time: now, rotation}});
          draw(rotation);
        }}
        function release(event, cancelled=false) {{
          if (!drag || event.pointerId !== drag.id) return;
          if (!cancelled) move(event);
          const released = drag;
          drag = null;
          if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
          canvas.style.cursor = 'grab';
          const distance = rotation-released.rotation;
          if (cancelled || Math.abs(distance) < 0.15) {{
            status.textContent = labels.wheel_drag_further;
            return;
          }}
          locked = true;
          canvas.style.cursor = 'wait';
          status.textContent = labels.wheel_starting;
          const releaseTime = performance.now();
          const recent = released.samples.filter(sample => sample.time >= releaseTime-120);
          const first = recent[0];
          const measuredVelocity = first ? (rotation-first.rotation)/Math.max(1,releaseTime-first.time) : 0;
          const velocity = Math.abs(measuredVelocity)>0.0001 ? measuredVelocity : Math.sign(distance)*0.0001;
          window.parent.postMessage({{type: 'wheel.start', spinKey,
            rotation, velocity: Math.max(-{MAX_RELEASE_SPEED}, Math.min({MAX_RELEASE_SPEED}, velocity))}}, '*');
        }}
        canvas.addEventListener('pointermove', move);
        canvas.addEventListener('pointerup', event => release(event));
        canvas.addEventListener('pointercancel', event => release(event, true));
        canvas.addEventListener('lostpointercapture', event => release(event, true));
      }}
      if (animate && targetIndex !== null && people.length) {{
        const current = rotation;
        const end = spinPlan.end_rotation;
        const duration = spinPlan.duration, startTime = performance.now();
        function frame(now) {{
          const t=Math.max(0,Math.min(1,(now-startTime)/duration));
          const eased=1-Math.pow(1-t,3);
          rotation=current+(end-current)*eased;
          draw(rotation);
          if (t<1) requestAnimationFrame(frame);
          else {{
            settled = true;
            draw(end);
            wrap.classList.add('finished');
            status.textContent=labels.wheel_result;
            status.style.color='#166534';
            window.parent.postMessage({{type: 'wheel.complete', spinKey}}, '*');
          }}
        }}
        requestAnimationFrame(frame);
      }}
    }})();
    </script>
    """


def winner_celebration_html(name, photo_uri, winner_title, language="en"):
    safe_name = json.dumps(name).replace("</", "<\\/")
    safe_title = json.dumps(winner_title).replace("</", "<\\/")
    safe_photo = json.dumps(photo_uri).replace("</", "<\\/")
    return f"""
    <div class="celebration">
      <div class="winner-photo" id="winnerPhoto"></div>
      <div class="winner-details">
        <div class="winner-title" id="winnerTitle"></div>
        <div class="winner-name" id="winnerName"></div>
        <div class="winner-subtitle">{translate('winner_subtitle', language)}</div>
      </div>
    </div>
    <style>
      html,body{{margin:0;background:transparent;font-family:Arial,sans-serif;}}
      *{{box-sizing:border-box;}}
      .celebration{{display:flex;align-items:center;gap:14px;max-width:480px;margin:0 auto;padding:16px;
        border:2px solid #eab308;border-radius:18px;
        background:radial-gradient(circle at top,#fff7cc,#fff 62%,#dcfce7);box-shadow:0 8px 28px #14532d22;}}
      .winner-photo{{flex:0 0 68px;height:68px;display:grid;place-items:center;border-radius:50%;border:3px solid #eab308;
        color:#166534;font-size:28px;font-weight:800;background:#dcfce7 center/cover no-repeat;animation:pop .5s ease-out both;}}
      .winner-details{{min-width:0;}}
      .winner-title{{color:#166534;font-size:12px;line-height:1.5;font-weight:800;}}
      .winner-name{{color:#991b1b;font-size:clamp(21px,5vw,28px);line-height:1.2;font-weight:900;margin-top:3px;overflow-wrap:anywhere;}}
      .winner-subtitle{{color:#166534;font-size:12px;line-height:1.5;margin-top:5px;}}
      @keyframes pop{{from{{transform:scale(.7);opacity:0}}to{{transform:scale(1);opacity:1}}}}
      @media(prefers-reduced-motion:reduce){{.winner-photo{{animation:none;}}}}
    </style>
    <script>
      document.documentElement.lang={json.dumps(language)};
      const nm={safe_name}, ttl={safe_title}, photo={safe_photo};
      document.getElementById('winnerName').textContent=nm;
      document.getElementById('winnerTitle').textContent='🏆 '+ttl+' 🏆';
      if(photo) document.getElementById('winnerPhoto').style.backgroundImage='url('+photo+')';
      else document.getElementById('winnerPhoto').textContent=nm.trim().charAt(0).toUpperCase();
    </script>
    """


def winner_confetti_html(spin_key):
    pieces = []
    for i in range(100):
        left = (i * 37) % 100
        delay = (i % 12) * 0.12
        duration = 3.8 + (i % 9) * 0.22
        drift = (i % 7 - 3) * 35
        color = COLORS[i % len(COLORS)]
        pieces.append(
            f'<i style="left:{left}%;background:{color};--delay:{delay:.2f}s;'
            f'--duration:{duration:.2f}s;--drift:{drift}px;'
            f'border-radius:{50 if i % 3 == 0 else 0}%"></i>'
        )
    return f"""
    <style>
      .winner-confetti{{position:fixed;inset:0;z-index:999999;pointer-events:none;overflow:hidden;
        animation:confetti-dismiss 8s step-end forwards;}}
      .winner-confetti i{{position:absolute;top:-24px;width:9px;height:15px;opacity:0;
        animation:winner-confetti-fall var(--duration) linear var(--delay) 1 both;}}
      @keyframes winner-confetti-fall{{
        0%{{opacity:1;transform:translate3d(0,-20px,0) rotate(0deg);}}
        80%{{opacity:1;}}
        100%{{opacity:0;transform:translate3d(var(--drift),calc(100vh + 60px),0) rotate(800deg);}}
      }}
      @keyframes confetti-dismiss{{to{{visibility:hidden;}}}}
      @media(prefers-reduced-motion:reduce){{.winner-confetti{{display:none;}}}}
    </style>
    <div class="winner-confetti" id="winner-confetti-{int(spin_key)}" aria-hidden="true">
      {''.join(pieces)}
    </div>
    """
