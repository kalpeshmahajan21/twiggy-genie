import { IBM_Plex_Mono, IBM_Plex_Sans, IBM_Plex_Sans_Devanagari } from "next/font/google";
import "./style.css";

const latin = IBM_Plex_Sans({ subsets: ["latin", "latin-ext"], weight: ["400", "500", "600"], variable: "--latin" });
const hindi = IBM_Plex_Sans_Devanagari({ subsets: ["devanagari"], weight: ["400", "500", "600"], variable: "--hindi" });
const mono = IBM_Plex_Mono({ subsets: ["latin", "latin-ext"], weight: ["400", "600"], variable: "--mono", display: "block", adjustFontFallback: false }); // for the bill. It loads with the page, so the first bill never has another font

const title = "CraveGenie";
const description = "CraveGenie, the AI ordering assistant for Twiggy. Order food by talking, in English, Hindi or Hinglish.";
// The picture for shared links is opengraph-image.png in this folder. Next.js adds it by itself.
export const metadata = {
  metadataBase: new URL("https://cravegenie.vercel.app"),
  title, description,
  openGraph: { title, description, url: "/", siteName: title, type: "website" },
  twitter: { card: "summary_large_image" },
};

export const viewport = { width: "device-width", initialScale: 1, viewportFit: "cover", themeColor: "#ffffff" };

export default function Layout({ children }) {
  return (
    <html lang="en" className={`${latin.variable} ${hindi.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
