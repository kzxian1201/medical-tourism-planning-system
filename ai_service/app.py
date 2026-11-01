# app.py
import streamlit as st
import asyncio
import json
from datetime import datetime, timedelta

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.graph import create_main_graph

# ==========================================
# Page Configuration
# ==========================================
st.set_page_config(
    page_title="MediJourney Architect",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded"
)

hide_st_style = """
            <style>
            #MainMenu {visibility: hidden;}
            footer {visibility: hidden;}
            header {visibility: hidden;}
            </style>
            """
st.markdown(hide_st_style, unsafe_allow_html=True)

# ==========================================
# Initialization
# ==========================================
@st.cache_resource
def init_system():
    config = AppConfig()
    app = create_main_graph(config)
    return app

try:
    agent_app = init_system()
except Exception as e:
    st.error(f"Failed to initialize the AI system: {e}")
    st.stop()

# ==========================================
# 3. Control Deck
# ==========================================
with st.sidebar:
    st.image("https://images.unsplash.com/photo-1538108149393-cebb47acddb2?auto=format&fit=crop&w=800&q=80", use_container_width=True)
    st.header("🛂 Patient Profile")
    
    patient_name = st.text_input("Full Name", value="Zheng Xian")
    nationality = st.selectbox("Nationality", ["Australian", "Nigerian", "Chinese", "American", "British"])
    
    st.divider()
    
    st.subheader("✈️ Trip Details")
    medical_purpose = st.selectbox("Medical Procedure", [
        "Comprehensive Health Screening", 
        "Heart Bypass Surgery (CABG)", 
        "Oncology Consultation",
        "IVF Treatment",
        "Knee Replacement"
    ])
    
    estimated_budget = st.number_input("Estimated Budget (USD)", value=10000, step=500, min_value=1000)
    
    default_dep = datetime.now() + timedelta(days=14)
    default_ret = default_dep + timedelta(days=7)
    
    col1, col2 = st.columns(2)
    with col1:
        departure_date = st.date_input("Departure", value=default_dep)
    with col2:
        return_date = st.date_input("Return", value=default_ret)
        
    st.divider()
    
    st.subheader("💡 Special Requirements")
    dietary_needs = st.multiselect("Dietary Restrictions", ["None", "Strict Vegan", "Gluten-Free (Celiac)", "Halal", "Low Sodium"], default=["None"])
    accessibility_needs = st.multiselect("Accessibility", ["None", "Wheelchair accessible", "Motorized Heavy Wheelchair", "Requires Medical Oxygen"], default=["None"])
    
    generate_btn = st.button("🚀 Generate Master Plan", use_container_width=True, type="primary")

# ==========================================
# The Stage
# ==========================================
st.title("MediJourney Architect 🏥✨")
st.markdown("*Your AI-powered, compliance-checked medical tourism planner.*")

if generate_btn:
    clean_dietary = [d for d in dietary_needs if d != "None"] if len(dietary_needs) > 1 else dietary_needs
    clean_access = [a for a in accessibility_needs if a != "None"] if len(accessibility_needs) > 1 else accessibility_needs
    
    dep_str = departure_date.strftime("%Y-%m-%d")
    ret_str = return_date.strftime("%Y-%m-%d")

    test_payload = {
        "user_input": f"I need a travel plan for {medical_purpose} in Penang. My departure date is {dep_str} and return date is {ret_str}.", 
        "user_profile": {
            "name": patient_name,
            "nationality": nationality,
            "preferences": {
                "dietary_needs": clean_dietary,
                "accessibility_needs": clean_access,
                "preferred_language": "English",
                "travel_class_preference": "Economy"
            },
            "current_trip": {
                "origin_city": "Sydney" if nationality == "Australian" else "Lagos" if nationality == "Nigerian" else "London", 
                "destination_country": "Malaysia",
                "medical_destination_city": "Penang",
                "estimated_budget_usd": float(estimated_budget),
                "departure_date": dep_str,
                "return_date": ret_str,
                "medical_purpose": medical_purpose,
                "companions": 0,
                "airport_pick_up_required": True
            }
        }
    }

    with st.status("🤖 AI Agents are orchestrating your journey...", expanded=True) as status:
        st.write("📥 Processing Patient Profile...")
        
        async def run_graph():
            st.write("🏥 Medical Dept: Searching knowledge base for top specialists...")
            result = await agent_app.ainvoke(test_payload)
            st.write("✈️ Travel Dept: Checking flights, visa requirements, and weather...")
            st.write("🚕 Logistics Dept: Organizing local transport and dietary needs...")
            st.write("🛡️ Compliance: Running Auditor constraints & financial circuit breakers...")
            return result
        
        try:
            final_state = asyncio.run(run_graph())
            status.update(label="✅ Master Plan Generated Successfully!", state="complete", expanded=False)
        except Exception as e:
            status.update(label="❌ System Error during planning.", state="error", expanded=True)
            st.error(f"Execution failed: {e}")
            st.stop()

    st.divider()
    
    if "final_proposal" in final_state and final_state["final_proposal"]:
        proposal = final_state["final_proposal"]
        
        prop_dict = proposal.model_dump() if hasattr(proposal, "model_dump") else proposal
        
        if proposal.status == "Budget_Insufficient":
            st.error(f"🚨 ALERT: {proposal.status}")
        elif proposal.status == "Plan_Failed":
             st.error(f"❌ ERROR: {proposal.status}")
        else:
            st.success(f"✅ STATUS: {proposal.status}")

        st.warning(proposal.disclaimer)

        tab1, tab2, tab3, tab4 = st.tabs(["🏥 Medical", "✈️ Travel", "🚕 Logistics", "💰 Budget"])
        
        itinerary = prop_dict.get("itinerary_details", {})
        
        with tab1:
            med_plan = itinerary.get("medical")
            if med_plan:
                st.subheader(med_plan.get("treatment_name", "Medical Procedure"))
                st.markdown(f"**Hospital:** {med_plan.get('clinic_name')} ({med_plan.get('clinic_location')})")
                st.markdown(f"**Estimated Cost:** {med_plan.get('estimated_cost_usd')}")
                st.markdown(f"**Recovery Days Needed:** {med_plan.get('required_recovery_days')}")
                st.info(med_plan.get("brief_description", ""))
            else:
                st.write("No medical details available.")

        with tab2:
            travel_plan = itinerary.get("travel")
            if travel_plan:
                weather = travel_plan.get("weather_info", {})
                if weather:
                    st.info(f"🌤️ **Weather Forecast ({weather.get('date_range')}):** {weather.get('condition', '')}, {weather.get('temperature_range', '')}. {weather.get('weather_advice', '')}")
                
                visa = travel_plan.get("visa_information", {})
                if visa:
                    if visa.get("visa_required", "").lower() == "yes":
                        st.error(f"🛂 **Visa Required:** {visa.get('visa_type', '')}. {visa.get('notes', '')}")
                    else:
                        st.success(f"🛂 **Visa Exempt:** {visa.get('stay_duration_notes', '')}. {visa.get('notes', '')}")
                
                hotels = travel_plan.get("accommodation_suggestions", [])
                if hotels:
                    st.subheader("🏨 Recommended Accommodation")
                    for h in hotels:
                        with st.expander(f"{h.get('name')} - {h.get('total_cost_estimate_usd')}"):
                            st.write(f"**Location:** {h.get('location')}")
                            st.write(f"**Accessibility:** {', '.join(h.get('accessibility_features', []))}")
                            st.write(f"**Notes:** {h.get('notes', '')}")
            else:
                 st.write("Travel planning was halted or skipped.")

        with tab3:
            logistics_plan = itinerary.get("logistics")
            if logistics_plan:
                services = logistics_plan.get("additional_local_services_suggestions", [])
                if services:
                    st.subheader("🛡️ Essential Services")
                    for s in services:
                        st.markdown(f"- **{s.get('service_name')}**: {s.get('estimated_cost', '')} - *{s.get('description', '')}*")
                
                diet = logistics_plan.get("dietary_recommendations", [])
                if diet:
                    st.subheader("🥗 Dietary Recommendations")
                    for d in diet:
                        st.markdown(f"- **{d.get('name')}**: {d.get('cuisine_type', '')} - *{d.get('notes', '')}*")
            else:
                st.write("Logistics planning was halted or skipped.")

        with tab4:
            budget = itinerary.get("budget_summary", {})
            if budget:
                st.subheader(f"Total Estimated Budget: ${budget.get('total_estimated_budget_usd', 0)} USD")
                st.json(budget.get("breakdown", {}))
            else:
                 st.write("Budget details unavailable.")

        with st.expander("🔍 View Raw Architect JSON Output"):
            st.json(prop_dict)

    elif "error_message" in final_state:
         st.error(f"❌ System Error: {final_state['error_message']}")

else:
    st.info("👈 Configure the patient profile on the sidebar and click **Generate Master Plan** to see the magic happen.")
    
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Welcome to MediJourney Architect")
        st.markdown("""
        This enterprise-grade AI system automatically orchestrates complex medical travel.
        It features:
        - 🏥 **Medical Triage:** Aligns procedures with MHTC elite hospitals.
        - 🛡️ **Financial Circuit Breaker:** Halts planning if budget is insufficient.
        - 🛫 **Fly-Safe Logic:** Ensures post-op recovery days are strictly met.
        - 🛂 **Visa Guardrail:** Dynamically checks border policies based on nationality.
        """)
    with col2:
         st.image("https://images.unsplash.com/photo-1579684385127-1ef15d508118?auto=format&fit=crop&w=600&q=80", caption="Precision Medical Planning")

# run this: streamlit run ai_service/app.py