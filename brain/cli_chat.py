from dotenv import load_dotenv
load_dotenv()
"""Interactive CLI chat tool to test the voice brain locally."""
import sys
from brain.agent_brain import VoiceAgentBrain, get_time_of_day_greeting
from storage.database import init_db


def main():
    init_db()
    tenant = sys.argv[1] if len(sys.argv) > 1 else "thalassa_goa"
    brain = VoiceAgentBrain(tenant=tenant)

    print("=" * 60)
    print(f"ðŸŽ™ï¸  Voice Agent Interactive CLI [Tenant: {tenant}]")
    print(f"Bot: {get_time_of_day_greeting('Thalassa')}")
    print("Type your questions below. Type 'exit' to quit.")
    print("=" * 60)

    history = []
    while True:
        try:
            user_input = input("\nGuest: ").strip()
            if not user_input:
                continue
            if user_input.lower() in ("exit", "quit", "q"):
                print("Goodbye!")
                break

            result = brain.chat_turn(user_input, history=history)
            reply = result.get("reply", "")
            route = result.get("route", "")
            ms = result.get("brain_ms", 0)

            print(f"Agent: {reply}")
            print(f"  â””â”€â”€ [Route: {route} | Latency: {ms}ms]")

            history.append({"role": "user", "content": user_input})
            history.append({"role": "assistant", "content": reply})

        except (KeyboardInterrupt, EOFError):
            print("\nExiting...")
            break


if __name__ == "__main__":
    main()

