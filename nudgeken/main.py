"""NudgeKen entry point. Run with: python -m nudgeken.main"""

from copy import deepcopy

from nudgeken.profile import (
    edit_limits,
    load_profile,
    log_changes,
    run_onboarding,
    save_profile,
    show_profile,
)


def main() -> None:
    profile = load_profile()
    if profile is None:
        profile = run_onboarding()
        save_profile(profile)
        print("\nProfile saved.")

    while True:
        print("\n=== NudgeKen ===")
        print("  1. View my profile")
        print("  2. Redo setup (status, income or style changed)")
        print("  3. Edit my limits")
        print("  4. Quit")
        choice = input("Enter a number: ").strip()

        if choice == "1":
            show_profile(profile)
        elif choice == "2":
            new_profile = run_onboarding()
            log_changes(profile, new_profile)
            save_profile(new_profile)
            profile = new_profile
            print("\nProfile updated.")
        elif choice == "3":
            old_profile = deepcopy(profile)
            edit_limits(profile)
            log_changes(old_profile, profile)
            save_profile(profile)
            print("\nLimits updated.")
        elif choice == "4":
            print("Bye!")
            break
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()