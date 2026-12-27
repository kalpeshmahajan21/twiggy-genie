"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { forgetToken, hasToken } from "./api";
import Chat from "./chat";
import Entrance from "./entrance";
import { mayInvite } from "./invitation_film";
import { mayLeave } from "./leave_guard";
import { pageOf, pathOf } from "./pages";
import ProfilePage from "./profile_page";
import { forgetChat, markVisited } from "./visit";
import Welcome from "./welcome";

export default function Page() {
  const [loggedIn, setLoggedIn] = useState(null); // null: we have not looked yet
  const [welcome, setWelcome] = useState(null); // the name that Genie says after a login. null: nothing to say
  const [invite, setInvite] = useState(false); // to "Hey Genie", after the welcome
  const endWelcome = useCallback(() => {
    setWelcome(null);
    setInvite(mayInvite(window.location.pathname));
  }, []);
  const endInvite = useCallback(() => setInvite(false), []);
  const page = pageOf(usePathname());
  const [hasChanges, setHasChanges] = useState(false); // in the profile, not saved

  useEffect(() => {
    if (hasToken()) markVisited(); // no film for somebody who was here before
    setLoggedIn(hasToken());
    if (!hasToken()) return;
    // The app opens. First we wait a moment, because a bill that still waits for an answer is more important.
    const timer = setTimeout(() => setInvite(mayInvite(window.location.pathname)), 1500);
    return () => clearTimeout(timer);
  }, []);

  // Changes the page and its address without loading anything again.
  const go = (next) => { if (next !== page) window.history.pushState(null, "", pathOf(next)); };

  // Back in the browser changes the address at once. So the profile stays on the screen until the user says that leaving is fine.
  useEffect(() => {
    if (page === "profile" || !hasChanges) return;
    if (mayLeave(hasChanges)) setHasChanges(false);
    else window.history.pushState(null, "", pathOf("profile"));
  }, [page, hasChanges]);

  function logOut() {
    setHasChanges(false);
    forgetToken();
    forgetChat();
    go("home");
    setLoggedIn(false);
  }

  if (loggedIn === null) return null;
  if (!loggedIn) return <Entrance onLogIn={(name) => { setWelcome(name); setLoggedIn(true); }} />;
  if (page === "profile" || hasChanges) return <ProfilePage onChanged={setHasChanges} onClose={() => go("home")} onLogOut={logOut} />;
  return (
    <>
      <Chat page={page} invite={invite} onInvited={endInvite} onLogOut={logOut} />
      {welcome !== null && <Welcome name={welcome} onEnd={endWelcome} />}
    </>
  );
}
