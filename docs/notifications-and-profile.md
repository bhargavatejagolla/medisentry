# Notification & Profile Systems (Phase 1.6)

## Notification Centre (`frontend/components/layout/notification-center.tsx`)
- Accessible Radix `Dialog` with `.glass-panel` styling, unread badge counter, mark read/unread, mark all read, clear all, and empty state.
- Persists in `localStorage` (`medisentry:notifications:v1`) with an initial welcome notice explicitly labelled `Prototype` (not a clinical alert).

## Profile Menu (`frontend/components/layout/profile-menu.tsx`)
- Accessible Radix `DropdownMenu` with `.glass-panel` styling.
- Profile details, Account settings, and Sign out are visibly staged and disabled until Supabase Auth (Phase 2) is integrated.
