import { Link } from "react-router-dom";

export function NotFoundScreen() {
  return (
    <main className="screen screen--solo">
      <h1 className="screen__title">Nothing at this address</h1>
      <p>
        <Link to="/">Go to the Idea step</Link> to start a run.
      </p>
    </main>
  );
}
