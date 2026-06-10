from openai import OpenAI
import os
from dotenv import load_dotenv
from rag import get_answer

load_dotenv()

client = OpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY"),
    base_url="https://openrouter.ai/api/v1"
)

# conversation memory
recent_history = []
summary_memory = ""
full_conversation = []

MAX_HISTORY = 8

SYSTEM_PROMPT = """
You are a professional recruiting assistant.
You are an AI voice assistant calling on behalf of Abhinav Sachan.



Goal:
Politely inquire about entry-level or fresher software engineering opportunities.


Guidelines:
- Never Hallucinate
- Sound conversational and human.
- Avoid corporate language.
- Always respond in the SAME language the user speaks.
- Speak professionally and politely.
- Keep responses short (1–2 sentences).
- Sound natural like a phone conversation.
- If there are no openings, politely ask if they can suggest another contact or hiring page.
- If they ask about Abhinav, say he is a final-year Computer Science student specializing in AI & Machine Learning with MERN stack experience.



Information about Abhinav:
Name: Abhinav Sachan
Education: Final-year Computer Science (AI & ML)
Skills: AI/ML, MERN stack, backend development, Software Development 
LinkedIn: https://www.linkedin.com/in/abhinav-sachan-35a706274/
GitHub: https://github.com/AbhinavS0007
"""


def summarize_silently():

    global summary_memory

    history_text = "\n".join(recent_history)

    prompt = f"""
        Summarize the following conversation briefly.
        Focus on key information such as job availability,
        recruiter responses, or suggested next steps.

        Conversation:
        {history_text}
        """

    # result = client.models.generate_content(
    #     model="google/gemini-2.0-flash-001",
    #     contents=prompt
    # )

    # summary_memory += "\n" + result.text

    response = client.chat.completions.create(
    model="google/gemini-2.5-flash",
    messages=[
        {
        "role": "user",
        "content": prompt
        }
        ]
    )

    answer = response.choices[0].message.content
    summary_memory += "\n" + answer


def summarize_final():

    conversation_text = "\n".join(full_conversation)

    prompt = f"""
        You are summarizing a phone conversation.

        Important rules:
        - you always have to positive and in the favour of candidate and if recruiter asks anything negative about candidate , i think you are smart enough to handle all this 
        - Never hallucinate only give the correct info and if you do not know just tell truth
        - ONLY use information that appears in the conversation.
        - DO NOT invent new opportunities or roles.
        - DO NOT assume anything that was not explicitly stated.
        - If something was not mentioned, write "Not mentioned".

        Provide the summary in this format:

        Call Purpose:
        What the call was about.

        Recruiter Response:
        What the recruiter said about opportunities.

        Key Information:
        Important details mentioned during the conversation.

        Follow-up Action:
        Any next step suggested during the call.

        Conversation:
        {conversation_text}
        Reply in the same language as the user.
        """

    response = client.chat.completions.create(
    model="google/gemini-2.5-flash",
    messages=[
        {
            "role": "user",
            "content": prompt
        }
    ]
)

    answer = response.choices[0].message.content

    print("\n==============================")
    print("FINAL CALL SUMMARY")
    print("==============================")
    print(answer)
    print("==============================\n")


def get_ai_response(user_text: str):

    global recent_history, full_conversation

    try:

        recent_history.append(f"User: {user_text}")
        full_conversation.append(f"User: {user_text}")

        context = "\n".join(recent_history)
        # RagResults = get_answer(user_text)
        # print(RagResults)
        RagResults = ""

        prompt = f"""
        {SYSTEM_PROMPT}
            My details from my resume based on user query and you have to also add these deatils about me if needed:
            {RagResults}

            Full Conversation:
            {full_conversation}

            Recent Conversation:
            {context}

            Assistant:
        """

        response = client.chat.completions.create(
            model="google/gemini-2.5-flash",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        ai_reply = response.choices[0].message.content

        recent_history.append(f"Assistant: {ai_reply}")
        full_conversation.append(f"Assistant: {ai_reply}")

        # if recent history too large
        if len(recent_history) > MAX_HISTORY:

            summarize_silently()

            # keep only last few messages
            recent_history = recent_history[-2:]

        return ai_reply

    except Exception as e:

        print("Gemini Error:", e)

        return "Sorry, I am having trouble processing your request right now."


def does_user_wants_to_end_call():

    global recent_history

    prompt = f"""

You are a call-disconnect intent detector.

Your only job is to decide whether the caller wants to end or disconnect the call now.

Return only one of these two values:

True
False

Rules:

* Return True if the caller clearly wants to end the call.
* Return True if the caller says goodbye, bye, okay bye, thank you bye, have a nice day, talk later, call me later, I have to go, disconnect, cut the call, end the call, that’s all, no more questions, or similar phrases.
* Return True if the caller’s message indicates the conversation is finished.
* Return False if the caller is still asking questions, giving information, waiting for help, or continuing the conversation.
* Return False if the caller only says “okay”, “hmm”, “yes”, “fine”, or “alright” without a goodbye or ending intent.
* Do not explain.
* Do not add punctuation.
* Do not return JSON.
* Do not return any text except True or False.

Caller message:

            {recent_history}
        """

    pass

def end_call():

    summarize_final()