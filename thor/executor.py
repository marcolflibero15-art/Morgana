import subprocess


class Executor:

    def run_shell(self, command: str):

        print(f"[THOR] executing shell: {command}")

        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True
        )

        return result.stdout, result.stderr