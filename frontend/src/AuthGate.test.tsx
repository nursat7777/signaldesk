import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuthGate } from "./AuthGate";
import { createMockService, ServiceError } from "./service";
import type { AuthService } from "./api-service";
function api(configured = false): AuthService {
  return {
    ...createMockService().service,
    getMe: vi.fn().mockRejectedValue(new ServiceError("unauthorized")),
    authStatus: vi.fn().mockResolvedValue({ configured }),
    logout: vi.fn().mockResolvedValue(undefined),
    loginUrl: "/api/auth/google",
  };
}
describe("Production authentication shell", () => {
  it("shows honest unconfigured state with no mock identities and localizes it", async () => {
    render(<AuthGate api={api()} />);
    await screen.findByText("Google sign-in needs configuration");
    expect(
      screen.queryByRole("link", { name: /Continue with Google/ }),
    ).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Demo identity")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Русский/ }));
    expect(
      screen.getByText("Необходимо настроить вход через Google"),
    ).toBeInTheDocument();
  });
  it("offers real Google URL only when configured", async () => {
    render(<AuthGate api={api(true)} />);
    expect(
      await screen.findByRole("link", { name: /Continue with Google/ }),
    ).toHaveAttribute("href", "/api/auth/google");
  });
  it("renders authorized workspace and signs out using backend", async () => {
    const m = createMockService();
    let loggedOut = false;
    const auth: AuthService = {
      ...m.service,
      getMe: async () => {
        if (loggedOut) throw new ServiceError("unauthorized");
        return m.service.getMe();
      },
      authStatus: async () => ({ configured: true }),
      logout: async () => {
        loggedOut = true;
      },
      loginUrl: "/api/auth/google",
    };
    render(<AuthGate api={auth} />);
    await screen.findByRole("button", { name: "Sign out" });
    expect(screen.queryByLabelText("Demo identity")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await screen.findByRole("link", { name: /Continue with Google/ });
    expect(loggedOut).toBe(true);
  });
  it("shows retry after network failure, never renders workspace", async () => {
    const a = api();
    a.getMe = vi.fn().mockRejectedValue(new ServiceError("network"));
    render(<AuthGate api={a} />);
    await screen.findByRole("alert");
    expect(
      screen.queryByRole("button", { name: "Add daily results" }),
    ).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(a.getMe).toHaveBeenCalledTimes(2));
  });
});

describe('Password registration forms #69', () => {
  it('validates confirmation before submitting and sends only chosen registration fields', async () => {
    const a = api();
    a.login = vi.fn();
    a.register = vi.fn().mockRejectedValue(new ServiceError('accountUnavailable'));
    render(<AuthGate api={a}/>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button',{name:'New here? Create account'}));
    await user.type(screen.getByLabelText('Name',{exact:true}),'Ada');
    await user.type(screen.getByLabelText('Email',{exact:true}),'ada@example.test');
    await user.type(screen.getByLabelText('Password',{exact:true}),'A long test passphrase');
    await user.type(screen.getByLabelText('Confirm password',{exact:true}),'A different passphrase');
    await user.click(screen.getByRole('button',{name:'Create account',exact:true}));
    expect(await screen.findByRole('alert')).toHaveTextContent('Passwords do not match');
    expect(a.register).not.toHaveBeenCalled();
    await user.clear(screen.getByLabelText('Confirm password',{exact:true}));
    await user.type(screen.getByLabelText('Confirm password',{exact:true}),'A long test passphrase');
    await user.click(screen.getByRole('button',{name:'Create account',exact:true}));
    await waitFor(()=>expect(a.register).toHaveBeenCalledWith({name:'Ada',email:'ada@example.test',password:'A long test passphrase'}));
    expect(await screen.findByRole('alert')).toHaveTextContent('This email cannot be registered');
  });
});
