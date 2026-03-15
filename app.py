import streamlit as st
import anthropic
import json
from datetime import datetime

st.set_page_config(page_title="Hiring Review Tool", page_icon="🎯", layout="wide")

st.markdown("""
<style>
    .main { max-width: 1100px; }
    .score-big { font-size: 3rem; font-weight: 700; line-height: 1; }
    .badge { display: inline-block; padding: 3px 10px; border-radius: 20px; font-size: 0.75rem; font-weight: 600; }
    .badge-green { background: #d1fae5; color: #065f46; }
    .badge-amber { background: #fef3c7; color: #92400e; }
    .badge-red { background: #fee2e2; color: #991b1b; }
    .badge-gray { background: #f3f4f6; color: #374151; }
    .section-label { font-size: 0.7rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: #6b7280; margin-bottom: 4px; }
    div[data-testid="stMetric"] { background: #f9fafb; border-radius: 8px; padding: 12px; }
</style>
""", unsafe_allow_html=True)

SYSTEM_PROMPT_TEMPLATE = """You are an expert recruiting evaluator helping assess candidates for a role.

ROLE DETAILS:
{jd}

Evaluate candidates on these dimensions (score 0-100 each):
1. tools - Tools & software proficiency relevant to the role
2. experience - Relevant experience and background  
3. content_niches - Content niches and vertical alignment
4. editing - Editing style, quality and craft
5. pacing - Pacing, storytelling and narrative instincts
6. brand_fit - Brand fit and culture alignment

Also assess:
- tools_detected: list of tools/software mentioned
- niches_detected: list of content niches/verticals
- strengths: 2-3 sentences on what's strong
- concerns: 1-2 sentences on gaps or risks
- recommendation: one of "strong yes", "yes", "maybe", "no"
- hm_summary: 2-3 sentence plain-English summary for a hiring manager

Respond ONLY in valid JSON. No preamble, no markdown. Format:
{{
  "overall": 82,
  "scores": {{
    "tools": 80,
    "experience": 85,
    "content_niches": 75,
    "editing": 82,
    "pacing": 78,
    "brand_fit": 88
  }},
  "tools_detected": ["Premiere Pro", "CapCut"],
  "niches_detected": ["sports", "music"],
  "strengths": "...",
  "concerns": "...",
  "recommendation": "yes",
  "hm_summary": "..."
}}"""

def init_state():
    if "candidates" not in st.session_state:
        st.session_state.candidates = []
    if "jd" not in st.session_state:
        st.session_state.jd = ""
    if "role_name" not in st.session_state:
        st.session_state.role_name = ""

def badge_html(rec):
    cls = {"strong yes": "badge-green", "yes": "badge-green", "maybe": "badge-amber", "no": "badge-red"}.get(rec.lower(), "badge-gray")
    return f'<span class="badge {cls}">{rec}</span>'

def score_color(s):
    if s >= 80: return "normal"
    if s >= 65: return "off"
    return "inverse"

def render_score_bar(label, value):
    pct = int(value)
    color = "#16a34a" if pct >= 80 else "#d97706" if pct >= 65 else "#dc2626"
    st.markdown(f"""
    <div style="margin-bottom:8px;">
        <div style="display:flex;justify-content:space-between;font-size:0.8rem;color:#6b7280;margin-bottom:3px;">
            <span>{label}</span><span style="font-weight:600;color:#111;">{value}</span>
        </div>
        <div style="background:#f3f4f6;border-radius:4px;height:5px;overflow:hidden;">
            <div style="width:{pct}%;height:100%;background:{color};border-radius:4px;"></div>
        </div>
    </div>""", unsafe_allow_html=True)

def score_candidate(name, resume, videos, notes, api_key, jd):
    client = anthropic.Anthropic(api_key=api_key)
    video_text = "\n".join([f"Video {i+1}: {v}" for i, v in enumerate(videos)]) if videos else "None provided"
    user_prompt = f"""Candidate: {name}

RESUME / BACKGROUND:
{resume}

VIDEO SAMPLES:
{video_text}

REVIEWER NOTES:
{notes or 'None'}

Please evaluate this candidate."""

    system = SYSTEM_PROMPT_TEMPLATE.format(jd=jd if jd else "No JD provided — use general social content creator criteria.")
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1000,
        system=system,
        messages=[{"role": "user", "content": user_prompt}]
    )
    raw = response.content[0].text.strip()
    return json.loads(raw.replace("```json", "").replace("```", "").strip())

def generate_share_summary(candidates, role_name, api_key):
    client = anthropic.Anthropic(api_key=api_key)
    sorted_c = sorted([c for c in candidates if c.get("scores")], key=lambda x: x["scores"]["overall"], reverse=True)
    candidate_data = "\n\n".join([
        f"#{i+1} {c['name']} — Overall: {c['scores']['overall']}/100 ({c['scores']['recommendation']})\n"
        f"Strengths: {c['scores']['strengths']}\nConcerns: {c['scores']['concerns']}\n"
        f"Videos: {', '.join(c['videos']) if c['videos'] else 'Not provided'}"
        for i, c in enumerate(sorted_c)
    ])
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=800,
        messages=[{"role": "user", "content": f"""Write a clean, professional hiring manager email summarizing these candidates for the {role_name} role. Be concise, direct, and include a clear recommendation on who to advance.

{candidate_data}

Format as a ready-to-send email."""}]
    )
    return response.content[0].text

init_state()

with st.sidebar:
    st.markdown("### Settings")
    api_key = st.text_input("Anthropic API key", type="password", placeholder="sk-ant-...")
    st.caption("Your key is never stored or shared.")
    st.divider()
    st.markdown("### Role setup")
    st.session_state.role_name = st.text_input("Role name", value=st.session_state.role_name, placeholder="Social Content Creator")
    st.session_state.jd = st.text_area("Paste job description", value=st.session_state.jd, height=200, placeholder="Paste the full JD here...")
    if st.session_state.jd:
        st.success("JD loaded")
    st.divider()
    st.markdown(f"**{len(st.session_state.candidates)}** candidate(s) added")
    if st.button("Clear all candidates", type="secondary"):
        st.session_state.candidates = []
        st.rerun()

role_display = st.session_state.role_name or "Hiring review"
st.title(f"🎯 {role_display}")
if st.session_state.role_name:
    st.caption(f"AI-powered candidate scoring · {datetime.now().strftime('%B %Y')}")

tab1, tab2, tab3, tab4 = st.tabs(["Add candidate", "Scorecards", "Compare & rank", "Share with HM"])

with tab1:
    if not api_key:
        st.warning("Add your Anthropic API key in the sidebar to enable AI scoring.")
    if not st.session_state.jd:
        st.info("Paste your JD in the sidebar to score candidates against the actual role requirements.")

    with st.form("candidate_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Full name *", placeholder="Jordan Lee")
        with col2:
            email = st.text_input("Email (optional)", placeholder="jordan@email.com")
        
        resume = st.text_area("Resume — paste text or key notes *", height=150,
            placeholder="Paste resume text, or bullet points: tools, past employers, content niches, experience...")
        
        st.markdown("**Video samples**")
        col1, col2, col3 = st.columns(3)
        with col1:
            v1 = st.text_input("Video 1 URL", placeholder="https://...")
        with col2:
            v2 = st.text_input("Video 2 URL", placeholder="https://...")
        with col3:
            v3 = st.text_input("Video 3 URL", placeholder="https://...")
        
        notes = st.text_area("Your notes on the videos", height=80,
            placeholder="e.g. Fast cuts, great hook, heavy sound design, felt native to social...")
        
        submitted = st.form_submit_button("Run AI scorecard", type="primary", use_container_width=True)

    if submitted:
        if not name:
            st.error("Please enter a candidate name.")
        elif not resume:
            st.error("Please paste some resume info.")
        elif not api_key:
            st.error("Please add your Anthropic API key in the sidebar.")
        else:
            videos = [v for v in [v1, v2, v3] if v.strip()]
            with st.spinner(f"Scoring {name}..."):
                try:
                    result = score_candidate(name, resume, videos, notes, api_key, st.session_state.jd)
                    st.session_state.candidates.append({
                        "id": datetime.now().isoformat(),
                        "name": name,
                        "email": email,
                        "resume": resume,
                        "videos": videos,
                        "notes": notes,
                        "scores": result
                    })
                    st.success(f"✓ {name} scored — overall {result['overall']}/100 ({result['recommendation']})")
                    st.balloons()
                except Exception as e:
                    st.error(f"Error: {str(e)}")

with tab2:
    if not st.session_state.candidates:
        st.info("No candidates yet — add one from the 'Add candidate' tab.")
    else:
        dims = [
            ("tools", "Tools & software"),
            ("experience", "Experience"),
            ("content_niches", "Content niches"),
            ("editing", "Editing style"),
            ("pacing", "Pacing & storytelling"),
            ("brand_fit", "Brand fit"),
        ]
        for c in st.session_state.candidates:
            s = c["scores"]
            with st.container():
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"### {c['name']} &nbsp; {badge_html(s['recommendation'])}", unsafe_allow_html=True)
                    if c["email"]:
                        st.caption(c["email"])
                with col2:
                    st.markdown(f'<div class="score-big">{s["overall"]}</div><div style="color:#6b7280;font-size:0.8rem;">/ 100</div>', unsafe_allow_html=True)
                
                col1, col2 = st.columns(2)
                with col1:
                    for key, label in dims[:3]:
                        render_score_bar(label, s["scores"][key])
                with col2:
                    for key, label in dims[3:]:
                        render_score_bar(label, s["scores"][key])
                
                if s.get("tools_detected"):
                    st.markdown('<div class="section-label">Tools detected</div>', unsafe_allow_html=True)
                    st.markdown(" ".join([f'`{t}`' for t in s["tools_detected"]]))
                
                if s.get("niches_detected"):
                    st.markdown('<div class="section-label">Content niches</div>', unsafe_allow_html=True)
                    st.markdown(" ".join([f'`{n}`' for n in s["niches_detected"]]))
                
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown('<div class="section-label">Strengths</div>', unsafe_allow_html=True)
                    st.markdown(s["strengths"])
                with col2:
                    st.markdown('<div class="section-label">Concerns</div>', unsafe_allow_html=True)
                    st.markdown(s["concerns"])
                
                if c["videos"]:
                    st.markdown('<div class="section-label">Video samples</div>', unsafe_allow_html=True)
                    for i, v in enumerate(c["videos"]):
                        st.markdown(f"[Sample {i+1} ↗]({v})")
                
                st.divider()

with tab3:
    scored = [c for c in st.session_state.candidates if c.get("scores")]
    if len(scored) < 2:
        st.info("Add at least 2 candidates to compare.")
    else:
        sorted_c = sorted(scored, key=lambda x: x["scores"]["overall"], reverse=True)
        
        st.markdown("### Ranked by overall score")
        for i, c in enumerate(sorted_c):
            s = c["scores"]
            col1, col2, col3, col4 = st.columns([0.5, 3, 1, 1])
            with col1:
                st.markdown(f"**#{i+1}**")
            with col2:
                st.markdown(f"**{c['name']}**")
                st.caption(", ".join(s.get("tools_detected", [])[:3]))
            with col3:
                st.markdown(f"**{s['overall']}**/100")
            with col4:
                st.markdown(badge_html(s["recommendation"]), unsafe_allow_html=True)
        
        st.divider()
        st.markdown("### Dimension breakdown")
        
        import pandas as pd
        rows = []
        for c in sorted_c:
            s = c["scores"]
            rows.append({
                "Candidate": c["name"],
                "Tools": s["scores"]["tools"],
                "Experience": s["scores"]["experience"],
                "Niches": s["scores"]["content_niches"],
                "Editing": s["scores"]["editing"],
                "Pacing": s["scores"]["pacing"],
                "Brand fit": s["scores"]["brand_fit"],
                "Overall": s["overall"],
            })
        df = pd.DataFrame(rows).set_index("Candidate")
        st.dataframe(df.style.background_gradient(cmap="RdYlGn", vmin=0, vmax=100), use_container_width=True)

with tab4:
    scored = [c for c in st.session_state.candidates if c.get("scores")]
    if not scored:
        st.info("No scored candidates yet.")
    else:
        sorted_c = sorted(scored, key=lambda x: x["scores"]["overall"], reverse=True)
        
        st.markdown("### Plain-text summary")
        lines = [
            f"CANDIDATE REVIEW SUMMARY",
            f"{st.session_state.role_name or 'Role'} — {datetime.now().strftime('%B %d, %Y')}",
            "",
        ]
        for i, c in enumerate(sorted_c):
            s = c["scores"]
            lines.append(f"#{i+1} {c['name']} — {s['overall']}/100 · {s['recommendation'].upper()}")
            lines.append(s["hm_summary"])
            if c["videos"]:
                lines.append("Videos: " + " | ".join(c["videos"]))
            lines.append("")
        lines.append("SCORES")
        lines.append("Candidate | Tools | Exp | Niches | Editing | Pacing | Brand fit | Overall")
        for c in sorted_c:
            s = c["scores"]
            sc = s["scores"]
            lines.append(f"{c['name']} | {sc['tools']} | {sc['experience']} | {sc['content_niches']} | {sc['editing']} | {sc['pacing']} | {sc['brand_fit']} | {s['overall']}")
        
        summary_text = "\n".join(lines)
        st.text_area("Copy this", summary_text, height=300)
        st.download_button("Download as .txt", summary_text, file_name=f"candidates_{datetime.now().strftime('%Y%m%d')}.txt", mime="text/plain")
        
        st.divider()
        st.markdown("### AI-drafted hiring manager email")
        if not api_key:
            st.warning("Add your API key in the sidebar to generate the email draft.")
        else:
            if st.button("Draft HM email", type="primary"):
                with st.spinner("Drafting email..."):
                    try:
                        email_draft = generate_share_summary(scored, st.session_state.role_name, api_key)
                        st.text_area("Ready to send", email_draft, height=300)
                        st.download_button("Download email draft", email_draft, file_name="hm_email_draft.txt", mime="text/plain")
                    except Exception as e:
                        st.error(f"Error: {str(e)}")
