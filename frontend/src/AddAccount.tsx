import { useState } from "react";
import type { FormEvent } from "react";

export function AddAccount() {
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setPending(true);
    setMessage("");
    try {
      const response = await fetch("/api/auth/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      if (response.ok) {
        form.reset();
        setMessage("Account created.");
      } else {
        setMessage(response.status === 409
          ? "An account already uses that email."
          : "Could not create the account. Check your details and try again.");
      }
    } catch {
      setMessage("Could not reach the server. Try again.");
    } finally {
      setPending(false);
    }
  }

  return <section aria-labelledby="add-account-heading">
    <h2 id="add-account-heading">Add a user</h2>
    <form onSubmit={(event) => void submit(event)}>
      <label>Email <input type="email" name="email" required /></label>
      <label>Initial password <input type="password" name="password"
        autoComplete="new-password" minLength={12} maxLength={256} required /></label>
      <label>Role <select name="role">
        <option value="recruiter">Recruiter</option>
        <option value="admin">Administrator</option>
      </select></label>
      <button type="submit" disabled={pending}>Create account</button>
    </form>
    <p role="status">{message}</p>
  </section>;
}
