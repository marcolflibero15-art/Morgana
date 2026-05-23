from core.orchestrator import Orchestrator
from core.memory.odin import OdinMemory
from core.thor import Thor
from core.morgana import Morgana


def main():

    print("\n🧭 Morgana Core System avviato\n")

    odin = OdinMemory()
    thor = Thor()
    morgana = Morgana()

    orchestrator = Orchestrator(odin, thor, morgana)

    print("[SYSTEM READY] Scrivi 'exit' per uscire\n")

    while True:

        try:

            text = input("Tu: ")

            if text.lower() == "exit":
                print("Shutdown Morgana...")
                break

            response = orchestrator.run(text)

            print("Morgana:", response)

        except Exception as e:
            print("[ERROR]", e)


if __name__ == "__main__":
    main()