import { Component, type ReactNode } from "react";
import { Problem } from "./Notice";

/** If one page fails, the menu and the student's answers stay. Going elsewhere clears it. */
export class PageGuard extends Component<
  { at: string; children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidUpdate(before: { at: string }) {
    if (this.state.failed && before.at !== this.props.at) this.setState({ failed: false });
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="page">
        <Problem
          title="This page stopped working"
          retry={() => this.setState({ failed: false })}
        >
          Your answers are still here. Try again, or choose another page from the menu.
        </Problem>
      </div>
    );
  }
}
