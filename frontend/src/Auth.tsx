import { lazy, Suspense, useEffect, useState } from "react";
import type { FormEvent } from "react";
const Workspace = lazy(() => import("./Workspace").then(({ Workspace }) => ({ default: Workspace })));

interface Account {
  email: string;
  role: "admin" | "recruiter";
}

type Mode = "login" | "recovery" | "reset";

export function Auth() {
  const token = typeof window === "undefined" ? null : new URLSearchParams(window.location.hash.slice(1)).get("token");
  const [mode, setMode] = useState<Mode>(
    token && window.location.pathname === "/reset-password" ? "reset" : "login",
  );
  const [account, setAccount] = useState<Account>();
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    async function loadSession() {
      const response = await fetch("/api/auth/me", { signal: abort.signal });
      if (response.ok) setAccount(await response.json() as Account);
    }
    void loadSession().catch(() => {
      if (!abort.signal.aborted) setMessage("Could not check your session.");
    });
    return () => abort.abort();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const route = { login: "login", recovery: "reset-request", reset: "reset-password" }[mode];
    const body = Object.fromEntries(fields);
    if (mode === "reset" && token) body.token = token;
    setPending(true);
    setMessage("");
    try {
      const response = await fetch("/api/auth/" + route, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        setMessage(mode === "login" && response.status === 401
          ? "Email or password is incorrect."
          : mode === "reset" && response.status === 422 ? "Use at least 15 characters, including 5 distinct characters."
          : "The request could not be completed. Check your details and try again.");
        return;
      }
      if (mode === "login") {
        setAccount(await response.json() as Account);
      } else if (mode === "recovery") {
        setMessage("If that email has an account, check your inbox for a reset link.");
      } else {
        setAccount(undefined);
        window.history.replaceState(null, "", "/");
        setMode("login");
        setMessage("Your password was updated. You can now sign in.");
      }
    } catch {
      setMessage("Could not reach the server. Try again.");
    } finally {
      setPending(false);
    }
  }

  async function logout() {
    setPending(true);
    try {
      const response = await fetch("/api/auth/logout", { method: "POST" });
      if (!response.ok && response.status !== 401) throw new Error("Sign-out failed");
      setAccount(undefined);
      setMessage("");
    } catch {
      setMessage("Could not sign out. Try again.");
    } finally {
      setPending(false);
    }
  }

  const heading = { login: "Sign in", recovery: "Recover your account", reset: "Set a new password" }[mode];
  if (account && mode !== "reset") {
    return <><Suspense fallback={<p role="status">Loading workspace…</p>}>
      <Workspace account={account} pending={pending} logout={() => void logout()} />
      </Suspense>
      {message && <p role="alert">{message}</p>}</>;
  }

  return <section aria-labelledby="auth-heading">
    <h2 id="auth-heading">{heading}</h2>
    <form onSubmit={(event) => void submit(event)}>
      {mode !== "reset" && <label>
        Email <input name="email" type="email" autoComplete="username" required />
      </label>}
      {mode !== "recovery" && <label>
        {mode === "reset" ? "New password" : "Password"}
        <input name="password" type="password" required
          minLength={mode === "reset" ? 15 : undefined}
          autoComplete={mode === "reset" ? "new-password" : "current-password"} />
      </label>}
      <button disabled={pending} type="submit">{heading}</button>
    </form>
    <p role="status">{message}</p>
    {mode !== "reset" && <button type="button" onClick={() => {
      setMessage("");
      setMode(mode === "login" ? "recovery" : "login");
    }}>{mode === "login" ? "Forgot password?" : "Back to sign in"}</button>}
  </section>;
}
