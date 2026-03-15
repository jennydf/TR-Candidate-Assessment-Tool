import streamlit as st
import anthropic
import json
import requests
from datetime import datetime

st.set_page_config(page_title="Hiring Review Tool", page_icon="🎯", layout="wide")

st.markdown("""
<style>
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

AIRTABLE_TABLE = "Candidates"

def get_secrets():
    try:
        return (
            st.secrets["ANTHROPIC_KEY"],
            st.secrets["AIRTABLE_TOKEN"],
            st.secrets["AIRTABLE_BASE_ID"]
        )
    except:
        return None, None, None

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

def airtable_headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

def load_candidates(token, base_id, role_filter=None):
    url = f"https://api.airtable.com/v0/{base_id}/{AIRTABLE_TABLE}"
    params = {}
    if role_filter:
        params["filterByFormula"] = f"{{Role}}='{role_filter}'"
    r = requests.get(url, headers=airtable_headers(token), params=params)
    if r.status_code != 200:
        return []
    records = r.json().get("records", [])
    candidates = []
    for rec in records:
        f = rec.get("fields", {})
        scores_raw = f.get("Scores", "{}")
        try:
            scores = json.loads(scores_raw)
        except:
            scores = {}
        videos_raw = f.get("Videos", "")
        videos = [v.strip() for v in videos_raw.split(",") if v.strip()]
        candidates.append({
            "id": rec["id"],
            "name": f.get("Name", ""),
            "email": f.get("Email", ""),
            "role": f.get("Role", ""),
            "resume": f.get("Resume", ""),
            "videos": videos,
            "notes": f.get("Notes", ""),
            "overall": f.get("Overall", 0),
            "recommendation": f.get("Recommendation", ""),
            "scores": scores,
            "hm_summary": f.get("HM Summary", ""),
        })
    return candidates

def save_candidate(token, base_id, candidate, scores):
    url = f"https://api.airtable.com/v0/{base_id}/{AIRTABLE_TABLE}"
    data = {
        "fields": {
            "Name": candidate["name"],
            "Email": candidate.get("email", ""),
            "Role": candidate.get("role", ""),
            "Resume": candidate["resume"],
            "Videos": ", ".join(candidate["videos"]),
            "Notes": candidate.get("notes", ""),
            "Overall": scores["overall"],
            "Recommendation": scores["recommendation"],
            "Scores": json.dumps(scores),
            "HM Summary": scores.get("hm_summary", ""),
        }
    }
    r = requests.post(url, headers=airtable_headers(token), json=data)
    return r.status_code == 200

def delete_candidate(token, base_id, record_id):
    url = f"https://api.airtable.com/v0/{base_id}/{AIRTABLE_TABLE}/{record_id}"
    r = requests.delete(url, headers=airtable_headers(token))
    return r.status_code == 200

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

def generate_hm_email(candidates, role_name, api_key):
    client = anthropic.Anthropic(api_key=api_key)
    sorted_c = sorted(candidates, key=lambda x: x.get("overall", 0), reverse=True)
    candidate_data = "\n\n".join([
        f"#{i+1} {c['name']} — Overall: {c['overall']}/100 ({c['recommendation']})\n"
        f"Summary: {c['hm_summary']}\n"
        f"Videos: {', '.join(c['videos']) if c['videos'] else 'Not provided'}"
        for i, c in enumerate(sorted_c)
    ])
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=800,
        messages=[{"role": "user", "content": f"""Write a clean, professional hiring manager email summarizing these candidates for the {role_name} role. Be concise, direct, include a clear recommendation on who to advance.

{candidate_data}

Format as a ready-to-send email."""}]
    )
    return response.content[0].text

def badge_html(rec):
    if not rec:
        return ""
    cls = {"strong yes": "badge-green", "yes": "badge-green", "maybe": "badge-amber", "no": "badge-red"}.get(rec.lower(), "badge-gray")
    return f'<span class="badge {cls}">{rec}</span>'

def render_score_bar(label, value):
    pct = int(value) if value else 0
    color = "#16a34a" if pct >= 80 else "#d97706" if pct >= 65 else "#dc2626"
    st.markdown(f"""
    <div style="margin-bottom:8px;">
        <div style="display:flex;justify-content:space-between;font-size:0.8rem;color:#6b7280;margin-bottom:3px;">
            <span>{label}</span><span style="font-weight:600;color:#111;">{pct}</span>
        </div>
        <div style="background:#f3f4f6;border-radius:4px;height:5px;overflow:hidden;">
            <div style="width:{pct}%;height:100%;background:{color};border-radius:4px;"></div>
        </div>
    </div>""", unsafe_allow_html=True)

anthropic_key, airtable_token, airtable_base = get_secrets()

with st.sidebar:
    st.markdown("### Settings")
    if not anthropic_key:
        anthropic_key = st.text_input("Anthropic API key", type="password", placeholder="sk-ant-...")
        st.caption("Or add to Streamlit secrets.")
    else:
        st.success("Anthropic API connected")
    
    if not airtable_token:
        st.warning("Airtable not configured. Add secrets to Streamlit.")
    else:
        st.success("Airtable connected")

    st.divider()
    st.markdown("### Role")
    role_name = st.text_input("Role name", placeholder="Social Content Creator")
    jd = st.text_area("Paste job description", height=180, placeholder="Paste the full JD here...")
    if jd:
        st.success("JD loaded")

role_display = role_name or "Hiring review"
st.title(f"🎯 {role_display}")
st.caption(f"AI-powered candidate scoring · {datetime.now().strftime('%B %Y')}")

tab1, tab2, tab3, tab4 = st.tabs(["Add candidate", "Scorecards", "Compare & rank", "Share with HM"])

with tab1:
    if not anthropic_key:
        st.warning("Add your Anthropic API key in the sidebar.")
    if not jd:
        st.info("Paste your JD in the sidebar to score against the actual role requirements.")

    with st.form("candidate_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Full name *", placeholder="Jordan Lee")
        with col2:
            email = st.text_input("Email (optional)", placeholder="jordan@email.com")
        resume = st.text_area("Resume — paste text or key notes *", height=150,
            placeholder="Paste resume text or bullet points...")
        st.markdown("**Video samples**")
        col1, col2, col3 = st.columns(3)
        with col1:
            v1 = st.text_input("Video 1 URL", placeholder="https://...")
        with col2:
            v2 = st.text_input("Video 2 URL", placeholder="https://...")
        with col3:
            v3 = st.text_input("Video 3 URL", placeholder="https://...")
        notes = st.text_area("Your notes on the videos", height=80,
            placeholder="e.g. Fast cuts, great hook, felt native to social...")
        submitted = st.form_submit_button("Run AI scorecard", type="primary", use_container_width=True)

    if submitted:
        if not name:
            st.error("Please enter a candidate name.")
        elif not resume:
            st.error("Please paste some resume info.")
        elif not anthropic_key:
            st.error("Please add your Anthropic API key.")
        else:
            videos = [v for v in [v1, v2, v3] if v.strip()]
            with st.spinner(f"Scoring {name}..."):
                try:
                    result = score_candidate(name, resume, videos, notes, anthropic_key, jd)
                    candidate = {
                        "name": name,
                        "email": email,
                        "role": role_name,
                        "resume": resume,
                        "videos": videos,
                        "notes": notes,
                    }
                    if airtable_token and airtable_base:
                        saved = save_candidate(airtable_token, airtable_base, candidate, result)
                        if saved:
                            st.success(f"✓ {name} scored and saved — {result['overall']}/100 ({result['recommendation']})")
                            st.balloons()
                        else:
                            st.warning(f"Scored but couldn't save to Airtable. Overall: {result['overall']}/100")
                    else:
                        st.success(f"✓ {name} scored — {result['overall']}/100 ({result['recommendation']}). Add Airtable secrets to save.")
                except Exception as e:
                    st.error(f"Error: {str(e)}")

with tab2:
    if not airtable_token or not airtable_base:
        st.warning("Airtable not connected — add secrets to Streamlit to load saved candidates.")
    else:
        if st.button("Refresh candidates"):
            st.rerun()
        candidates = load_candidates(airtable_token, airtable_base, role_filter=role_name if role_name else None)
        if not candidates:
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
            for c in candidates:
                s = c["scores"]
                sc = s.get("scores", {})
                with st.container():
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        st.markdown(f"### {c['name']} &nbsp; {badge_html(c['recommendation'])}", unsafe_allow_html=True)
                        if c["email"]:
                            st.caption(c["email"])
                    with col2:
                        st.markdown(f'<div class="score-big">{c["overall"]}</div><div style="color:#6b7280;font-size:0.8rem;">/ 100</div>', unsafe_allow_html=True)

                    col1, col2 = st.columns(2)
                    with col1:
                        for key, label in dims[:3]:
                            render_score_bar(label, sc.get(key, 0))
                    with col2:
                        for key, label in dims[3:]:
                            render_score_bar(label, sc.get(key, 0))

                    if s.get("tools_detected"):
                        st.markdown('<div class="section-label">Tools detected</div>', unsafe_allow_html=True)
                        st.markdown(" ".join([f'`{t}`' for t in s["tools_detected"]]))
                    if s.get("niches_detected"):
                        st.markdown('<div class="section-label">Content niches</div>', unsafe_allow_html=True)
                        st.markdown(" ".join([f'`{n}`' for n in s["niches_detected"]]))

                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown('<div class="section-label">Strengths</div>', unsafe_allow_html=True)
                        st.markdown(s.get("strengths", ""))
                    with col2:
                        st.markdown('<div class="section-label">Concerns</div>', unsafe_allow_html=True)
                        st.markdown(s.get("concerns", ""))

                    if c["videos"]:
                        st.markdown('<div class="section-label">Video samples</div>', unsafe_allow_html=True)
                        for i, v in enumerate(c["videos"]):
                            st.markdown(f"[Sample {i+1} ↗]({v})")

                    if st.button(f"Remove {c['name']}", key=f"del_{c['id']}"):
                        delete_candidate(airtable_token, airtable_base, c["id"])
                        st.rerun()
                    st.divider()

with tab3:
    if not airtable_token or not airtable_base:
        st.warning("Airtable not connected.")
    else:
        candidates = load_candidates(airtable_token, airtable_base, role_filter=role_name if role_name else None)
        scored = [c for c in candidates if c.get("overall")]
        if len(scored) < 2:
            st.info("Add at least 2 candidates to compare.")
        else:
            import pandas as pd
            sorted_c = sorted(scored, key=lambda x: x["overall"], reverse=True)
            st.markdown("### Ranked by overall score")
            for i, c in enumerate(sorted_c):
                col1, col2, col3, col4 = st.columns([0.5, 3, 1, 1])
                with col1:
                    st.markdown(f"**#{i+1}**")
                with col2:
                    st.markdown(f"**{c['name']}**")
                with col3:
                    st.markdown(f"**{c['overall']}**/100")
                with col4:
                    st.markdown(badge_html(c["recommendation"]), unsafe_allow_html=True)
            st.divider()
            st.markdown("### Dimension breakdown")
            rows = []
            for c in sorted_c:
                sc = c["scores"].get("scores", {})
                rows.append({
                    "Candidate": c["name"],
                    "Tools": sc.get("tools", 0),
                    "Experience": sc.get("experience", 0),
                    "Niches": sc.get("content_niches", 0),
                    "Editing": sc.get("editing", 0),
                    "Pacing": sc.get("pacing", 0),
                    "Brand fit": sc.get("brand_fit", 0),
                    "Overall": c["overall"],
                })
            df = pd.DataFrame(rows).set_index("Candidate")
            st.dataframe(df.style.background_gradient(cmap="RdYlGn", vmin=0, vmax=100), use_container_width=True)

with tab4:
    if not airtable_token or not airtable_base:
        st.warning("Airtable not connected.")
    else:
        candidates = load_candidates(airtable_token, airtable_base, role_filter=role_name if role_name else None)
        scored = [c for c in candidates if c.get("overall")]
        if not scored:
            st.info("No scored candidates yet.")
        else:
            sorted_c = sorted(scored, key=lambda x: x["overall"], reverse=True)
            lines = [
                f"CANDIDATE REVIEW SUMMARY",
                f"{role_name or 'Role'} — {datetime.now().strftime('%B %d, %Y')}",
                "",
            ]
            for i, c in enumerate(sorted_c):
                lines.append(f"#{i+1} {c['name']} — {c['overall']}/100 · {c['recommendation'].upper()}")
                lines.append(c.get("hm_summary", ""))
                if c["videos"]:
                    lines.append("Videos: " + " | ".join(c["videos"]))
                lines.append("")
            lines.append("SCORES")
            for c in sorted_c:
                sc = c["scores"].get("scores", {})
                lines.append(f"{c['name']} | Tools {sc.get('tools','—')} · Exp {sc.get('experience','—')} · Niches {sc.get('content_niches','—')} · Editing {sc.get('editing','—')} · Pacing {sc.get('pacing','—')} · Brand fit {sc.get('brand_fit','—')} | Overall {c['overall']}")
            summary_text = "\n".join(lines)

            st.markdown("### Plain-text summary")
            st.text_area("Copy this", summary_text, height=250)
            st.download_button("Download as .txt", summary_text, file_name=f"candidates_{datetime.now().strftime('%Y%m%d')}.txt")

            st.divider()
            st.markdown("### AI-drafted HM email")
            if st.button("Draft email", type="primary"):
                with st.spinner("Drafting..."):
                    try:
                        draft = generate_hm_email(scored, role_name, anthropic_key)
                        st.text_area("Ready to send", draft, height=300)
                        st.download_button("Download draft", draft, file_name="hm_email_draft.txt")
                    except Exception as e:
                        st.error(f"Error: {str(e)}")
