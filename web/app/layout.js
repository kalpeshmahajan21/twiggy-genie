import "./style.css";

export const metadata = {
  title: "CraveGenie",
  description: "CraveGenie, the AI ordering assistant for Twiggy",
};

export default function Layout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
