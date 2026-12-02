"""
review.py - after you press Stop, delete or edit steps in the terminal before the final files are written.

Commands:   del 3        delete step 3
            del 2,5-7    delete steps 2, 5, 6 and 7
            edit 4       change the sentence of step 4
            done         (or just press Enter) finish and save
"""

from . import writers

HELP = "Commands: del 3 | del 2,5-7 | edit 4 | done (or press Enter)"


def parse_numbers(text, maximum):
    """Turn '2,5-7' into [2, 5, 6, 7]. Raises ValueError for anything invalid."""
    numbers = set()
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        low, _, high = part.partition("-")
        for number in range(int(low), int(high or low) + 1):
            if number < 1 or number > maximum:
                raise ValueError("there is no step %d" % number)
            numbers.add(number)
    if not numbers:
        raise ValueError("give a step number, e.g. del 3")
    return sorted(numbers)


def show_steps(steps):
    """Print the numbered list of steps."""
    print("\nYour steps:")
    for number, step in enumerate(steps, 1):
        print("  %d. %s" % (number, step["text"]))


def review_steps(recorder, ask=input):
    """Let the user remove or rename steps. `ask` is the function used to read a line (input by default)."""
    if len(writers.finished(recorder.steps)) < 2:
        return
    print("\nReview your steps before they are saved. " + HELP)
    while True:
        steps = writers.finished(recorder.steps)
        show_steps(steps)
        try:
            command = ask("review> ").strip()
        except EOFError:
            return
        if command in ("", "done"):
            return
        word, _, arg = command.partition(" ")
        try:
            if word.lower() in ("del", "delete"):
                for number in reversed(parse_numbers(arg, len(steps))):
                    removed = steps[number - 1]
                    recorder.steps.remove(removed)
                    if removed["kind"] == "open":
                        print("  (note: the script will no longer open the website)")
            elif word.lower() == "edit":
                number = parse_numbers(arg, len(steps))[0]
                new_text = ask("new text> ").strip()
                if new_text:
                    steps[number - 1]["text"] = new_text
            else:
                print(HELP)
        except ValueError as exc:
            print("  Could not do that: %s. %s" % (exc, HELP))
