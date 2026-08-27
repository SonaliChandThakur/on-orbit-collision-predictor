"use client";

import { useEffect, useState } from "react";

import { DataRow, ErrorNote, Field, LoadingBlock, Panel, Spinner } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import type { Profile } from "@/lib/types";

export default function ProfilePage() {
  const { user, setUser, refresh } = useAuth();

  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);

  // Seeded lazily rather than synced from an effect. The app shell blocks
  // rendering until `user` is loaded, so it is already populated on first render.
  const [account, setAccount] = useState(() => ({
    first_name: user?.first_name ?? "",
    last_name: user?.last_name ?? "",
    organization: user?.organization ?? "",
    username: user?.username ?? "",
  }));
  const [accountError, setAccountError] = useState<string | null>(null);
  const [accountMessage, setAccountMessage] = useState<string | null>(null);
  const [savingAccount, setSavingAccount] = useState(false);

  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileMessage, setProfileMessage] = useState<string | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);

  const [passwords, setPasswords] = useState({ current_password: "", new_password: "", confirm: "" });
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [passwordMessage, setPasswordMessage] = useState<string | null>(null);
  const [savingPassword, setSavingPassword] = useState(false);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const data = await api.profile();
        if (!cancelled) setProfile(data);
      } catch {
        if (!cancelled) setProfile(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  async function saveAccount(event: React.FormEvent) {
    event.preventDefault();
    setAccountError(null);
    setAccountMessage(null);
    setSavingAccount(true);
    try {
      setUser(await api.updateMe(account));
      setAccountMessage("Account details saved.");
    } catch (caught) {
      setAccountError(caught instanceof ApiError ? caught.detail : "Could not save your details.");
    } finally {
      setSavingAccount(false);
    }
  }

  async function saveProfile(event: React.FormEvent) {
    event.preventDefault();
    if (!profile) return;
    setProfileError(null);
    setProfileMessage(null);
    setSavingProfile(true);
    try {
      setProfile(await api.updateProfile(profile));
      setProfileMessage("Preferences saved.");
      await refresh();
    } catch (caught) {
      setProfileError(caught instanceof ApiError ? caught.detail : "Could not save preferences.");
    } finally {
      setSavingProfile(false);
    }
  }

  async function changePassword(event: React.FormEvent) {
    event.preventDefault();
    setPasswordError(null);
    setPasswordMessage(null);

    if (passwords.new_password !== passwords.confirm) {
      setPasswordError("The new passwords do not match.");
      return;
    }

    setSavingPassword(true);
    try {
      await api.changePassword(passwords.current_password, passwords.new_password);
      setPasswords({ current_password: "", new_password: "", confirm: "" });
      setPasswordMessage("Password updated. Your existing sessions stay signed in.");
    } catch (caught) {
      setPasswordError(caught instanceof ApiError ? caught.detail : "Could not change password.");
    } finally {
      setSavingPassword(false);
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Profile & settings</h1>
        <p className="mt-1 text-sm text-muted">{user?.email}</p>
      </header>

      <div className="grid gap-6 lg:grid-cols-3">
        <Panel title="Account" className="lg:col-span-2">
          <form onSubmit={saveAccount} className="space-y-4 px-5 py-4">
            <ErrorNote message={accountError} />
            {accountMessage && (
              <p className="rounded-lg border border-accent/40 bg-accent/10 px-4 py-2.5 text-sm text-accent">
                {accountMessage}
              </p>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="First name">
                <input
                  className="input"
                  value={account.first_name}
                  onChange={(event) => setAccount({ ...account, first_name: event.target.value })}
                />
              </Field>
              <Field label="Last name">
                <input
                  className="input"
                  value={account.last_name}
                  onChange={(event) => setAccount({ ...account, last_name: event.target.value })}
                />
              </Field>
            </div>

            <Field label="Display username">
              <input
                className="input"
                value={account.username}
                onChange={(event) => setAccount({ ...account, username: event.target.value })}
              />
            </Field>

            <Field label="Organization">
              <input
                className="input"
                value={account.organization}
                onChange={(event) => setAccount({ ...account, organization: event.target.value })}
              />
            </Field>

            <button type="submit" className="btn-primary" disabled={savingAccount}>
              {savingAccount && <Spinner className="border-void/40 border-t-void" />}
              Save account
            </button>
          </form>
        </Panel>

        <Panel title="Access">
          <dl className="px-5 py-2">
            <DataRow label="Email" value={user?.email ?? "—"} />
            <DataRow label="Role" value={user?.role ?? "—"} />
            <DataRow label="Administrator" value={user?.is_admin ? "Yes" : "No"} />
            <DataRow label="Joined" value={formatDateTime(user?.date_joined)} />
            <DataRow label="Last login" value={formatDateTime(user?.last_login)} />
          </dl>
          <p className="border-t border-hull px-5 py-3 text-xs leading-relaxed text-muted">
            Roles are assigned by an administrator. Viewers have read-only access; analysts and
            operators can ingest CDMs and run assessments.
          </p>
        </Panel>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Preferences">
          {loading ? (
            <LoadingBlock label="Loading preferences" />
          ) : !profile ? (
            <p className="px-5 py-6 text-sm text-muted">Preferences are unavailable.</p>
          ) : (
            <form onSubmit={saveProfile} className="space-y-4 px-5 py-4">
              <ErrorNote message={profileError} />
              {profileMessage && (
                <p className="rounded-lg border border-accent/40 bg-accent/10 px-4 py-2.5 text-sm text-accent">
                  {profileMessage}
                </p>
              )}

              <Field label="Display name">
                <input
                  className="input"
                  value={profile.display_name}
                  onChange={(event) => setProfile({ ...profile, display_name: event.target.value })}
                />
              </Field>

              <Field label="Title">
                <input
                  className="input"
                  value={profile.title}
                  onChange={(event) => setProfile({ ...profile, title: event.target.value })}
                  placeholder="Conjunction Analyst"
                />
              </Field>

              <Field label="Bio">
                <textarea
                  className="input min-h-[80px]"
                  value={profile.bio}
                  onChange={(event) => setProfile({ ...profile, bio: event.target.value })}
                />
              </Field>

              <Field
                label="Alert threshold (Pc)"
                hint="You are notified about events at or above this probability. The operational default is 1e-4."
              >
                <input
                  className="input mono"
                  value={profile.alert_threshold}
                  onChange={(event) =>
                    setProfile({ ...profile, alert_threshold: Number(event.target.value) })
                  }
                />
              </Field>

              <label className="flex cursor-pointer items-center gap-2 text-sm text-muted">
                <input
                  type="checkbox"
                  className="accent-accent"
                  checked={profile.email_alerts}
                  onChange={(event) =>
                    setProfile({ ...profile, email_alerts: event.target.checked })
                  }
                />
                Email me when an event crosses my threshold
              </label>

              <button type="submit" className="btn-primary" disabled={savingProfile}>
                {savingProfile && <Spinner className="border-void/40 border-t-void" />}
                Save preferences
              </button>
            </form>
          )}
        </Panel>

        <Panel title="Change password">
          <form onSubmit={changePassword} className="space-y-4 px-5 py-4">
            <ErrorNote message={passwordError} />
            {passwordMessage && (
              <p className="rounded-lg border border-accent/40 bg-accent/10 px-4 py-2.5 text-sm text-accent">
                {passwordMessage}
              </p>
            )}

            <Field label="Current password">
              <input
                type="password"
                required
                autoComplete="current-password"
                className="input"
                value={passwords.current_password}
                onChange={(event) =>
                  setPasswords({ ...passwords, current_password: event.target.value })
                }
              />
            </Field>

            <Field label="New password" hint="At least 8 characters.">
              <input
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                className="input"
                value={passwords.new_password}
                onChange={(event) =>
                  setPasswords({ ...passwords, new_password: event.target.value })
                }
              />
            </Field>

            <Field label="Confirm new password">
              <input
                type="password"
                required
                autoComplete="new-password"
                className="input"
                value={passwords.confirm}
                onChange={(event) => setPasswords({ ...passwords, confirm: event.target.value })}
              />
            </Field>

            <button type="submit" className="btn-primary" disabled={savingPassword}>
              {savingPassword && <Spinner className="border-void/40 border-t-void" />}
              Update password
            </button>
          </form>
        </Panel>
      </div>
    </div>
  );
}
