import requests
import streamlit as st


# ---------------------------------------------------------
# CONFIG
# ---------------------------------------------------------

API_URL = "http://localhost:8000"

st.set_page_config(
    page_title="Insurance Claims Assistant",
    page_icon="🛡️",
    layout="centered",
)


# ---------------------------------------------------------
# SESSION STATE
# ---------------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "backend_session_id" not in st.session_state:
    st.session_state.backend_session_id = None

if "claim_state" not in st.session_state:
    st.session_state.claim_state = {}


# ---------------------------------------------------------
# TITLE
# ---------------------------------------------------------

st.title("🛡️ Claims Intelligence Copilot")

st.caption(
    "Hey there! 👋 I'm Cleo, your Claims Intelligence Copilot. "
    " From policy exclusions to fraud indicators and payout estimates, I'm here to help you connect the dots."
)


# ---------------------------------------------------------
# SIDEBAR
# ---------------------------------------------------------

with st.sidebar:

    st.header("Claim Session")

    # Check backend
    try:
        health = requests.get(
            f"{API_URL}/health",
            timeout=3,
        )

        if health.ok:
            st.success("Backend connected")
        else:
            st.error("Backend unavailable")

    except Exception:
        st.error("Backend unavailable")

    claim_state = st.session_state.claim_state

    if claim_state:

        st.write(
            "**Policy:**",
            claim_state.get("policy_number") or "Not provided"
        )

        st.write(
            "**Incident:**",
            claim_state.get("incident_type") or "Not identified"
        )

        damage = claim_state.get("estimated_damage")

        if damage is not None:
            st.write(
                "**Estimated damage:**",
                f"${damage:,.2f}"
            )

    if st.session_state.backend_session_id:

        st.caption(
            "Session: "
            + st.session_state.backend_session_id[:8]
            + "..."
        )

    if st.button("Start New Claim"):

        st.session_state.messages = []
        st.session_state.backend_session_id = None
        st.session_state.claim_state = {}

        st.rerun()


# ---------------------------------------------------------
# INITIAL MESSAGE
# ---------------------------------------------------------

if not st.session_state.messages:

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": (
                "Hello. Please describe what happened "
                "and I will help assess the insurance claim."
            )
        }
    )


# ---------------------------------------------------------
# DISPLAY CHAT HISTORY
# ---------------------------------------------------------

for message in st.session_state.messages:

    with st.chat_message(
        message["role"]
    ):
        st.markdown(
            message["content"]
        )


# ---------------------------------------------------------
# USER INPUT
# ---------------------------------------------------------

claim_text = st.chat_input(
    "Describe your claim..."
)


if claim_text:

    # Display user message
    st.session_state.messages.append(
        {
            "role": "user",
            "content": claim_text,
        }
    )

    with st.chat_message("user"):
        st.markdown(claim_text)


    # -----------------------------------------------------
    # CALL FASTAPI
    # -----------------------------------------------------

    payload = {
        "claim_text": claim_text,
        "session_id":
            st.session_state.backend_session_id,
    }

    with st.chat_message("assistant"):

        with st.status(
            "Assessing claim...",
            expanded=False
        ):

            try:

                response = requests.post(
                    f"{API_URL}/claim",
                    json=payload,
                    timeout=120,
                )

                if response.status_code >= 400:
                     st.error(
                          f"Backend error {response.status_code}: "
                          f"{response.text}"
                          )
                     st.stop()
                #response.raise_for_status()

                data = response.json()


                # Save backend conversation ID
                st.session_state.backend_session_id = (
                    data.get("session_id")
                )


                # Save structured claim memory
                if data.get("claim_state"):

                    st.session_state.claim_state = (
                        data["claim_state"]
                    )


                # -----------------------------------------
                # BACKEND NEEDS MORE INFORMATION
                # -----------------------------------------

                if (
                    data.get("status")
                    == "needs_information"
                ):

                    assistant_text = data.get(
                        "message",
                        "Please provide more information."
                    )


                # -----------------------------------------
                # CLAIM PROCESSING COMPLETE
                # -----------------------------------------

                else:

                    result = data.get("result")

                    # Agent may return an escalation dict
                    if isinstance(result, dict):

                        if (
                            result.get("status")
                            == "escalated"
                        ):

                            assistant_text = (
                                "⚠️ **Manual review required**\n\n"
                                + result.get(
                                    "reason",
                                    "The claim requires review."
                                )
                            )

                        else:

                            assistant_text = str(result)

                    else:

                        assistant_text = (
                            result
                            or "Claim assessment completed."
                        )


                st.markdown(
                    assistant_text
                )


            except requests.exceptions.RequestException as exc:

                assistant_text = (
                    "I couldn't connect to the claims "
                    "processing service. Please check "
                    "that the backend is running."
                )

                st.error(
                    assistant_text
                )
            except requests.exceptions.Timeout:
                assistant_text = (
                    "The claims service took too long to respond."
                    )
                st.error(assistant_text)
            except Exception as exc:
                assistant_text = (
                    f"Unexpected error: {str(exc)}"
                    )
                st.error(assistant_text)


    # Save assistant response
    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": assistant_text,
        }
    )

    st.rerun()