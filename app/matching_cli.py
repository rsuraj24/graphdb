from .matching_agent import build_agent, respond


def main() -> None:
    agent = build_agent()
    thread_id = "cli-session"
    print("Candidate matching assistant. Type 'quit' to exit.")
    while True:
        try:
            message = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if message.casefold() in {"quit", "exit"}:
            break
        if not message:
            continue
        try:
            result = respond(agent, message, thread_id)
            print(f"\nAgent: {result.get('response', 'No report generated.')}\n")
        except Exception as exc:
            print(f"\nAgent error: {exc}\n")


if __name__ == "__main__":
    main()