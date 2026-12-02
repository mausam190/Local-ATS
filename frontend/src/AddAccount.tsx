import { useState } from "react";
import type { FormEvent } from "react";

export function AddAccount() {
  const [message, setMessage] = useState("");
  const [invite, setInvite] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setPending(true);
    setMessage("");
    setInvite("");
    try {
      const response = await fetch("/api/auth/invites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      if (response.ok) {
        form.reset();
        setInvite((await response.json()).url);
        setMessage("Share this single-use invitation privately. It expires in 24 hours.");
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
      <label>Role <select name="role">
        <option value="recruiter">Recruiter</option>
        <option value="admin">Administrator</option>
      </select></label>
      <button type="submit" disabled={pending}>Create invitation</button>
    </form>
    <p role="status">{message}</p>
    {invite && <label>Invitation link<input readOnly value={invite} onFocus={e => e.target.select()} /></label>}
  </section>;
}
