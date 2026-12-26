import Page from "../page";
import { PAGES } from "../pages";

// The same app at every address. An address that is not in the list does not exist.
export const dynamicParams = false;
export const generateStaticParams = () => PAGES.map((page) => ({ page }));

export default function PageAtAddress() {
  return <Page />;
}
