# ADR 0018 · Staff account link

## Decision

An employee can reference one membership from the same school. An authorized operator links the employee explicitly using the account's sign-in identifier. An account can be linked to one employee. Existing staff records start with an empty link.

The directory uses the linked account to display existing teaching assignments. The link changes the staff directory and leaves teaching assignments and access grants in their existing systems. Changing or clearing a link is recorded in the employee audit history.

## Access

Reading the staff record requires `people.read`. Linking an account requires `people.write` and `users.read`. The directory response includes assignment labels and omits the linked user's sign-in identifier.
