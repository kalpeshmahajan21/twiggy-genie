"use client";

import { useEffect, useState } from "react";
import { forgetToken, hasToken } from "./api";
import Chat from "./chat";
import Login from "./login";
import ProfilePage from "./profile_page";

export default function Page() {
  const [loggedIn, setLoggedIn] = useState(null); // null: we have not looked yet
  const [inProfile, setInProfile] = useState(false);

  useEffect(() => setLoggedIn(hasToken()), []);

  function logOut() {
    forgetToken();
    setInProfile(false);
    setLoggedIn(false);
  }

  if (loggedIn === null) return null;
  if (!loggedIn) return <Login onLogIn={() => setLoggedIn(true)} />;
  if (inProfile) return <ProfilePage onClose={() => setInProfile(false)} onLogOut={logOut} />;
  return <Chat onOpenProfile={() => setInProfile(true)} onLogOut={logOut} />;
}
