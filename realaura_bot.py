import streamlit as st
import pandas as pd
import google.generativeai as genai
from datetime import datetime, timedelta
import json
import os
import re

# Page config
st.set_page_config(page_title="PropertyPro AI Assistant", page_icon="🏡", layout="wide")

# Custom CSS
st.markdown("""
<style>
    .stChatMessage { padding: 1rem; border-radius: 0.5rem; }
    .property-card {
        border: 1px solid #ddd; border-radius: 10px; padding: 15px; margin: 10px 0;
        background-color: #282929; box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .property-image { border-radius: 8px; margin: 10px 0; }
</style>
""", unsafe_allow_html=True)

# JSON file paths
VISIT_DATA_FILE = "visit_schedules.json"
USER_DATA_FILE = "user_data.json"

# === JSON Helper Functions ===
def load_json_file(filename):
    """Load data from JSON file or return empty list"""
    if os.path.exists(filename):
        try:
            with open(filename, 'r') as f:
                return json.load(f)
        except Exception as e:
            st.error(f"Error loading {filename}: {str(e)}")
    return []

def save_json_file(filename, data):
    """Save data to JSON file with proper formatting"""
    try:
        with open(filename, 'w') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        st.error(f"Error saving {filename}: {str(e)}")
        return False

# === Visit Scheduling ===
def save_visit_schedule(visit_data):
    """Save structured visit schedule in JSON"""
    visits = load_json_file(VISIT_DATA_FILE)
    
    # Generate structured visit record
    visit_record = {
        "visit_id": f"VISIT-{len(visits) + 1:04d}",
        "property_id": visit_data.get("property_id"),
        "name": visit_data.get("name", "Not Provided"),
        "contact": visit_data.get("contact", "Not Provided"),
        "date": visit_data.get("date", "TBD"),
        "time": visit_data.get("time", "TBD"),
        "people_count": visit_data.get("people_count", 1),
        "status": "scheduled",
        "scheduled_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    
    visits.append(visit_record)
    
    if save_json_file(VISIT_DATA_FILE, visits):
        return visit_record
    return None

# === Session Management ===
def get_or_create_session_id():
    if 'session_id' not in st.session_state:
        st.session_state.session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    return st.session_state.session_id

def save_user_data():
    """Save user profile, chat, and preferences"""
    session_id = get_or_create_session_id()
    user_data = {
        'user_details': st.session_state.user_details,
        'chat_history': st.session_state.messages,
        'preferences': {
            'shown_properties': list(st.session_state.shown_properties),
            'last_updated': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    }
    
    all_users = load_json_file(USER_DATA_FILE)
    user_entry = {
        'user_id': session_id,
        'name': st.session_state.user_details.get('name', 'Unknown'),
        'contact': st.session_state.user_details.get('contact', 'Not provided'),
        'data': user_data,
        'session_start': st.session_state.get('session_start', datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        'last_activity': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    
    # Update or append
    for i, user in enumerate(all_users):
        if user['user_id'] == session_id:
            all_users[i] = user_entry
            break
    else:
        all_users.append(user_entry)
    
    return save_json_file(USER_DATA_FILE, all_users)

def export_chat_history():
    """Export full session as downloadable JSON"""
    return json.dumps({
        'session_id': get_or_create_session_id(),
        'user_details': st.session_state.user_details,
        'chat_messages': st.session_state.messages,
        'visit_schedules': st.session_state.visit_schedules,
        'export_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }, indent=4, ensure_ascii=False)

# === Text Extraction Helpers ===
def extract_user_name(text):
    patterns = [
        r"my name is (\w+)", r"i'?m (\w+)", r"i am (\w+)",
        r"call me (\w+)", r"this is (\w+)", r"name'?s? (\w+)"
    ]
    for pattern in patterns:
        match = re.search(pattern, text.lower())
        if match:
            return match.group(1).capitalize()
    return None

def extract_contact_number(text):
    pattern = r'(\+?91[-\s]?)?[6-9]\d{9}'
    match = re.search(pattern, text)
    if match:
        return re.sub(r'[-\s]', '', match.group(0).replace('+91', ''))
    return None

def extract_budget(text):
    patterns = [
        r'(\d+(?:\.\d+)?)\s*(?:cr|crore)',
        r'(\d+(?:\.\d+)?)\s*(?:l|lakh)',
        r'budget.*?(\d+(?:\.\d+)?)'
    ]
    for pattern in patterns:
        match = re.search(pattern, text.lower())
        if match:
            return match.group(1)
    return None

# === Date & Time Parsing ===
def parse_date_input(date_str):
    today = datetime.now().date()
    date_str = date_str.lower().strip()

    if any(x in date_str for x in ['today']):
        return today.strftime("%Y-%m-%d")
    elif any(x in date_str for x in ['tomorrow']):
        return (today + timedelta(days=1)).strftime("%Y-%m-%d")
    elif 'day after' in date_str:
        return (today + timedelta(days=2)).strftime("%Y-%m-%d")
    elif 'next week' in date_str:
        return (today + timedelta(weeks=1)).strftime("%Y-%m-%d")

    # Try DD/MM/YYYY or YYYY-MM-DD
    match = re.search(r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})', date_str) or \
            re.search(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})', date_str)
    if match:
        return date_str.split()[0]  # return as-is if format matches
    return (today + timedelta(days=1)).strftime("%Y-%m-%d")  # default: tomorrow

def parse_time_input(time_str):
    match = re.search(r'(\d{1,2})\s*(?::(\d{2}))?\s*(am|pm)?', time_str, re.I)
    if match:
        hour, minute, period = match.groups()
        minute = minute or "00"
        period = period.upper() if period else "PM"
        return f"{hour.zfill(2)}:{minute} {period}"
    return "03:00 PM"  # default

# === Property & AI Logic ===
def get_property_summary(df):
    return f"""
PROPERTY DATABASE SUMMARY:
Total Properties: {len(df)}
Types: {df['property_type'].value_counts().to_dict()}
Price Range: ₹{df['price_amount'].min()} - ₹{df['price_amount'].max()} Lakhs
Cities: {df['location_city'].value_counts().to_dict()}
Areas: {df['location_area'].value_counts().to_dict()}
BHK: {df['bedrooms'].value_counts().to_dict()}
Amenities: Schools({df['school_nearby'].sum()}), Hospital({df['hospital_nearby'].sum()}), Gym({df['gym'].sum()})
Full Data: {df.to_json(orient='records')}
"""

def create_system_prompt(summary):
    return f"""You are Priya, a warm and expert property agent at PropertyPro.
Speak casually and naturally: "Hey!", "Awesome!", "Perfect match!"
Greet, collect name/contact/budget naturally.
Recommend 2-3 properties with excitement.
Always ask: "Want to schedule a visit?" after showing properties.
Use property_id like PROP-PUNE1044.
Never invent data.
After interest, collect: name, contact, date, time.
Database: {summary}
"""

def extract_property_ids(text):
    return re.findall(r'PROP-[A-Z0-9]+', text)

def display_property_card(prop, df):
    if prop in st.session_state.shown_properties:
        return
    row = df[df['property_id'] == prop].iloc[0]
    st.markdown(f"""
    <div class="property-card">
        <h4>🏠 {row['title']}</h4>
        <p><strong>ID:</strong> {row['property_id']} | <strong>Location:</strong> {row['location_area']}, {row['location_city']}</p>
        <p><strong>Price:</strong> ₹{row['price_amount']} Lakhs | <strong>Size:</strong> {row['built_up_area_sqft']} sqft</p>
        <p><strong>{row['bedrooms']} BHK • {row['bathrooms']} Bath</strong></p>
    </div>
    """, unsafe_allow_html=True)
    if pd.notna(row.get('image_url')):
        st.image(row['image_url'], use_container_width=True)
    st.session_state.shown_properties.add(prop)

def detect_visit_intent(message):
    keywords = ['visit', 'see', 'view', 'appointment', 'schedule', 'book', 'show']
    return any(k in message.lower() for k in keywords)

def extract_visit_info(user_msg, last_prop_id):
    info = {}
    if last_prop_id:
        info['property_id'] = last_prop_id

    # Date
    date_match = re.search(r'\b(tomorrow|today|next week|day after|\d{1,2}[/-]\d{1,2})', user_msg, re.I)
    if date_match:
        info['date'] = parse_date_input(date_match.group(0))

    # Time
    time_match = re.search(r'(\d{1,2}\s*(?::\d{2})?\s*(?:am|pm))', user_msg, re.I)
    if time_match:
        info['time'] = parse_time_input(time_match.group(0))

    return info

# === Chat with Gemini ===
def chat_with_agent(user_message, api_key):
    if st.session_state.property_data is None:
        return "Hey! Please upload the property CSV in the sidebar first! 😊"

    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-2.5-flash')

        # Extract user info
        if name := extract_user_name(user_message):
            st.session_state.user_details['name'] = name
        if contact := extract_contact_number(user_message):
            st.session_state.user_details['contact'] = contact
        if budget := extract_budget(user_message):
            st.session_state.user_details['budget'] = budget

        # Build prompt
        summary = get_property_summary(st.session_state.property_data)
        system = create_system_prompt(summary)
        context = f"{system}\nUser Info: {json.dumps(st.session_state.user_details)}\n\n"

        for msg in st.session_state.messages[-10:]:
            role = "Client" if msg["role"] == "user" else "Priya"
            context += f"{role}: {msg['content']}\n"
        context += f"Client: {user_message}\nPriya:"

        response = model.generate_content(context).text

        # Handle visit scheduling
        prop_ids = extract_property_ids(response)
        last_prop = prop_ids[-1] if prop_ids else None

        if detect_visit_intent(user_message):
            visit_info = extract_visit_info(user_message, last_prop or list(st.session_state.shown_properties)[-1] if st.session_state.shown_properties else None)
            if visit_info.get('property_id'):
                visit_record = {
                    "property_id": visit_info['property_id'],
                    "name": st.session_state.user_details.get('name', 'Guest'),
                    "contact": st.session_state.user_details.get('contact', 'Not provided'),
                    "date": visit_info.get('date', 'TBD'),
                    "time": visit_info.get('time', 'TBD'),
                    "people_count": 1
                }
                saved_visit = save_visit_schedule(visit_record)
                if saved_visit:
                    st.session_state.visit_schedules.append(saved_visit)
                    st.success(f"Visit Scheduled! ID: {saved_visit['visit_id']}")
                    response += f"\n\n✅ **Visit Scheduled!** ID: `{saved_visit['visit_id']}` for {saved_visit['date']} at {saved_visit['time']}"

        save_user_data()
        return response

    except Exception as e:
        return f"Oops! Something went wrong. Try again? 😅"

# === Initialize Session State ===
for key in ['messages', 'user_details', 'property_data', 'visit_schedules', 'shown_properties', 'session_start']:
    if key not in st.session_state:
        st.session_state[key] = [] if key in ['messages', 'visit_schedules'] else {} if key == 'user_details' else None if key == 'property_data' else set() if key == 'shown_properties' else datetime.now().strftime("%Y-%m-%d %H:%M:%S")

session_id = get_or_create_session_id()

# === Sidebar ===
with st.sidebar:
    st.title("🏡 PropertyPro AI")
    st.markdown(f"**Session:** `{session_id}`")
    st.markdown("---")

    api_key = st.text_input("Gemini API Key", type="password", key="api_key")
    uploaded_file = st.file_uploader("Upload Property CSV", type=['csv'])

    if uploaded_file:
        try:
            st.session_state.property_data = pd.read_csv(uploaded_file)
            st.success(f"Loaded {len(st.session_state.property_data)} properties")
            with st.expander("Preview"):
                st.dataframe(st.session_state.property_data.head(3))
        except Exception as e:
            st.error(f"Error: {e}")

    st.markdown("---")
    if st.session_state.user_details:
        st.subheader("👤 Profile")
        for k, v in st.session_state.user_details.items():
            st.write(f"**{k.title()}:** {v}")

    if st.session_state.visit_schedules:
        st.markdown("---")
        st.subheader("📅 Visits")
        for v in st.session_state.visit_schedules:
            with st.expander(f"{v['visit_id']} - {v['property_id']}"):
                st.json(v, expanded=False)

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("💾 Save"):
            st.success("Saved!" if save_user_data() else "Failed")
    with col2:
        if st.button("📥 Export"):
            st.download_button("Download Chat", export_chat_history(), f"chat_{session_id}.json", "application/json")

    with st.expander("All Visits"):
        st.json(load_json_file(VISIT_DATA_FILE))
    with st.expander("All Users"):
        st.json(load_json_file(USER_DATA_FILE))

    if st.button("🔄 Clear Chat"):
        save_user_data()
        for key in ['messages', 'user_details', 'shown_properties', 'visit_schedules']:
            st.session_state[key] = [] if 'list' in str(type(st.session_state[key])) else {} if key == 'user_details' else set()
        st.rerun()

# === Main Chat ===
st.title("💬 Chat with Priya – Your Property Expert")

# Display messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and st.session_state.property_data is not None:
            for pid in extract_property_ids(msg["content"]):
                display_property_card(pid, st.session_state.property_data)

# Initial greeting
if not st.session_state.messages and st.session_state.property_data is not None and api_key:
    greeting = "Hey there! 👋 I'm Priya from PropertyPro. What's your name?"
    st.session_state.messages.append({"role": "assistant", "content": greeting})
    with st.chat_message("assistant"):
        st.markdown(greeting)
elif not st.session_state.messages:
    st.info("👈 Upload CSV + Enter API Key to start!")

# Chat input
if prompt := st.chat_input("Type your message..."):
    if not api_key:
        st.error("Enter Gemini API Key in sidebar!")
    elif st.session_state.property_data is None:
        st.error("Upload property CSV first!")
    else:
        with st.chat_message("user"):
            st.markdown(prompt)
        st.session_state.messages.append({"role": "user", "content": prompt})

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                response = chat_with_agent(prompt, api_key)
                st.markdown(response)
                for pid in extract_property_ids(response):
                    display_property_card(pid, st.session_state.property_data)
        st.session_state.messages.append({"role": "assistant", "content": response})