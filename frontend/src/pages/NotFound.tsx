import { Link } from "react-router-dom";
import { Card, EmptyState } from "../components/ui";

export default function NotFound() {
  return (
    <Card>
      <EmptyState title="Page not found">
        The page you requested does not exist. <Link className="link" to="/">Return to the overview</Link>.
      </EmptyState>
    </Card>
  );
}
