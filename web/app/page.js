"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { forgetToken, hasToken } from "./api";
import Chat from "./chat";
import Entrance from "./entrance";
import { pageOf, pathOf } from "./pages";
import ProfilePage from "./profile_page";
import { forgetChat, markVisited } from "./visit";
import Welcome from "./welcome";

export default function Page() {
  const [loggedIn, setLoggedIn] = useState(null); // null: we have not looked yet
  const [welcome, setWelcome] = useState(null); // the name that Genie says after a login. null: nothing to say
  const endWelcome = useCallback(() => setWelcome(null), []);
  const page = pageOf(usePathname());

  useEffect(() => {
    if (hasToken()) markVisited(); // no film for somebody who was here before
    setLoggedIn(hasToken());
  }, []);

  // Changes the page and its address without loading anything again.
  const go = (next) => { if (next !== page) window.history.pushState(null, "", pathOf(next)); };

  function logOut() {
    forgetToken();
    forgetChat();
    go("home");
    setLoggedIn(false);
  }

  if (loggedIn === null) return null;
  if (!loggedIn) return <Entrance onLogIn={(name) => { setWelcome(name); setLoggedIn(true); }} />;
  if (page === "profile") return <ProfilePage onClose={() => go("home")} onLogOut={logOut} />;
  return (
    <>
      <Chat page={page} onLogOut={logOut} />
      {welcome !== null && <Welcome name={welcome} onEnd={endWelcome} />}
    </>
  );
}
