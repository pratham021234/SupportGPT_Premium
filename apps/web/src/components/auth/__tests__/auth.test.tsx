import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";
import { ProtectedRoute } from "@/components/auth/protected-route";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";
import { SessionsManager } from "@/components/auth/sessions-manager";
import { SignInForm } from "@/components/auth/sign-in-form";
import { SignUpForm } from "@/components/auth/sign-up-form";
import { VerificationPendingView } from "@/components/auth/verification-pending-view";
import { VerifyEmailView } from "@/components/auth/verify-email-view";
import * as apiClient from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";

const mockPush = vi.fn();
const mockReplace = vi.fn();
const mockRefresh = vi.fn();
const mockRouter = {
  push: mockPush,
  replace: mockReplace,
  refresh: mockRefresh,
};
let mockSearchParams = new URLSearchParams();
let mockPathname = "/sign-in";

vi.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  useSearchParams: () => mockSearchParams,
  usePathname: () => mockPathname,
}));

const sampleUser = {
  id: "u-1",
  full_name: "Elena Vance",
  email: "elena@northstar.example",
  is_email_verified: true,
  status: "active",
  memberships: [
    {
      id: "org-1",
      name: "Northstar Support",
      slug: "northstar-support",
      role: "owner",
      status: "active",
      is_default: true,
    },
  ],
  current_organization: {
    id: "org-1",
    name: "Northstar Support",
    slug: "northstar-support",
    role: "owner",
    status: "active",
    is_default: true,
  },
};

function mockAuthState(overrides: Partial<authProvider.AuthContextValue> = {}) {
  vi.spyOn(authProvider, "useAuth").mockReturnValue({
    status: "unauthenticated",
    user: null,
    reloadUser: vi.fn().mockResolvedValue(null),
    setAuthenticatedUser: vi.fn(),
    clearAuth: vi.fn(),
    signOut: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  });
}

beforeEach(() => {
  vi.restoreAllMocks();
  mockPush.mockReset();
  mockReplace.mockReset();
  mockRefresh.mockReset();
  mockSearchParams = new URLSearchParams();
  mockPathname = "/sign-in";
});

describe("Authentication frontend flows", () => {
  it("validates registration inputs and redirects to verification-pending on success", async () => {
    mockAuthState();
    const user = userEvent.setup({ delay: null });
    const registerSpy = vi.spyOn(apiClient, "registerOwner").mockResolvedValue({
      user_id: "u-1",
      email: "elena@northstar.example",
      organization_id: "org-1",
      organization_name: "Northstar Support",
      verification_email_sent: false,
      delivery_status: "smtp_unconfigured",
      expires_in_hours: 24,
      message: "Account created without SMTP configured.",
    });

    render(<SignUpForm />);

    await user.click(screen.getByRole("button", { name: /create organization account/i }));
    expect(await screen.findByText(/full name must be at least 2 characters/i)).toBeInTheDocument();
    expect(screen.getByText(/you must accept the terms/i)).toBeInTheDocument();
    expect(registerSpy).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText(/full name/i), "Elena Vance");
    await user.type(screen.getByLabelText(/work email/i), "elena@northstar.example");
    await user.type(screen.getByLabelText(/organization name/i), "Northstar Support");
    await user.type(screen.getByLabelText(/^password/i), "CorrectHorseBatteryStaple!");
    await user.type(screen.getByLabelText(/confirm password/i), "DifferentPassword!");
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: /create organization account/i }));

    expect(await screen.findByText(/passwords do not match/i)).toBeInTheDocument();
    expect(registerSpy).not.toHaveBeenCalled();

    const confirmInput = screen.getByLabelText(/confirm password/i);
    await user.clear(confirmInput);
    await user.type(confirmInput, "CorrectHorseBatteryStaple!");
    await user.click(screen.getByRole("button", { name: /create organization account/i }));

    await waitFor(() => {
      expect(registerSpy).toHaveBeenCalledTimes(1);
      expect(mockPush).toHaveBeenCalledWith(
        expect.stringContaining("/verification-pending?email=elena%40northstar.example"),
      );
    });
  });

  it("toggles password visibility and displays backend login error states", async () => {
    mockAuthState();
    const user = userEvent.setup({ delay: null });
    vi.spyOn(apiClient, "loginWithPassword").mockRejectedValue(
      new apiClient.ApiClientError("Invalid email or password.", 401, "invalid_credentials"),
    );

    render(<SignInForm />);

    const passwordInput = screen.getByLabelText(/^password/i);
    expect(passwordInput).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: /show password/i }));
    expect(passwordInput).toHaveAttribute("type", "text");

    await user.type(screen.getByLabelText(/work email/i), "elena@northstar.example");
    await user.type(passwordInput, "WrongPassword123");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
  });

  it("verifies email token and routes to verification-success or verification-error", async () => {
    mockSearchParams = new URLSearchParams({ token: "valid-token-value-1234567890" });
    const verifySpy = vi.spyOn(apiClient, "verifyEmailToken").mockResolvedValue({
      verified: true,
      email: "elena@northstar.example",
      message: "Verified",
    });

    render(<VerifyEmailView />);

    await waitFor(() => {
      expect(verifySpy).toHaveBeenCalledWith("valid-token-value-1234567890");
      expect(mockReplace).toHaveBeenCalledWith(
        "/verification-success?email=elena%40northstar.example",
      );
    });
  });

  it("handles forgot-password generic confirmation and reset-password mismatch validation", async () => {
    const user = userEvent.setup({ delay: null });
    vi.spyOn(apiClient, "forgotPasswordRequest").mockResolvedValue({
      message:
        "If an active account matches that email address, reset instructions were processed.",
      email_delivery_configured: false,
    });

    render(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText(/work email/i), "elena@northstar.example");
    await user.click(screen.getByRole("button", { name: /send reset instructions/i }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      /if an active account matches that email address/i,
    );

    mockSearchParams = new URLSearchParams({ token: "reset-token-value-1234567890" });
    render(<ResetPasswordForm />);
    await user.type(screen.getByLabelText(/^new password/i), "BrandNewPassword123!");
    await user.type(screen.getByLabelText(/confirm new password/i), "MismatchPassword!");
    await user.click(screen.getByRole("button", { name: /reset password/i }));

    expect(await screen.findByText(/passwords do not match/i)).toBeInTheDocument();
  });

  it("protects private routes for unauthenticated and unverified users", async () => {
    mockPathname = "/account/sessions";
    mockAuthState({ status: "unauthenticated", user: null });

    const { rerender } = render(
      <ProtectedRoute>
        <div>Secret Sessions Panel</div>
      </ProtectedRoute>,
    );

    expect(screen.queryByText("Secret Sessions Panel")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith("/sign-in?next=%2Faccount%2Fsessions");
    });

    mockAuthState({
      status: "authenticated",
      user: { ...sampleUser, is_email_verified: false },
    });
    rerender(
      <ProtectedRoute>
        <div>Secret Sessions Panel</div>
      </ProtectedRoute>,
    );
    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith(
        "/verification-pending?email=elena%40northstar.example",
      );
    });

    mockAuthState({ status: "authenticated", user: sampleUser });
    rerender(
      <ProtectedRoute>
        <div>Secret Sessions Panel</div>
      </ProtectedRoute>,
    );
    expect(screen.getByText("Secret Sessions Panel")).toBeInTheDocument();
  });

  it("lists active sessions and revokes selected and other sessions", async () => {
    mockAuthState({ status: "authenticated", user: sampleUser });
    const user = userEvent.setup({ delay: null });

    vi.spyOn(apiClient, "fetchUserSessions").mockResolvedValue({
      sessions: [
        {
          id: "sess-1",
          is_current: true,
          device_label: "Chrome on Windows",
          user_agent: "Mozilla/5.0 Chrome/130.0",
          ip_address_masked: "203.0.113.0/24",
          remember_me: true,
          created_at: "2026-11-26T10:00:00Z",
          last_active_at: "2026-11-26T12:00:00Z",
          expires_at: "2026-12-26T10:00:00Z",
        },
        {
          id: "sess-2",
          is_current: false,
          device_label: "Safari on macOS",
          user_agent: "Mozilla/5.0 Safari/605.1",
          ip_address_masked: null,
          remember_me: false,
          created_at: "2026-11-25T10:00:00Z",
          last_active_at: "2026-11-26T09:00:00Z",
          expires_at: "2026-12-02T10:00:00Z",
        },
      ],
    });
    const revokeSpy = vi
      .spyOn(apiClient, "revokeUserSession")
      .mockResolvedValue({ message: "Session revoked successfully." });
    const logoutOthersSpy = vi
      .spyOn(apiClient, "logoutAllSessions")
      .mockResolvedValue({ message: "Signed out from all other sessions (0 revoked)." });

    render(<SessionsManager />);

    expect(await screen.findByText("Chrome on Windows")).toBeInTheDocument();
    expect(screen.getByText("Safari on macOS")).toBeInTheDocument();
    expect(screen.getByText("Current session")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /revoke session/i }));

    await waitFor(() => {
      expect(revokeSpy).toHaveBeenCalledWith("sess-2");
      expect(screen.queryByText("Safari on macOS")).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /sign out all devices/i }));
    await waitFor(() => {
      expect(logoutOthersSpy).toHaveBeenCalledWith(false);
    });
  });

  it("distinguishes accepted, failed, and unconfigured delivery states on verification-pending", async () => {
    const user = userEvent.setup({ delay: null });
    mockSearchParams = new URLSearchParams({
      email: "elena@northstar.example",
      sent: "false",
      status: "provider_unconfigured",
    });

    const resendSpy = vi.spyOn(apiClient, "resendVerificationEmail");
    render(<VerificationPendingView />);

    expect(
      screen.getByText(/outbound email provider configuration is missing in this environment/i),
    ).toBeInTheDocument();

    resendSpy.mockResolvedValueOnce({
      message:
        "If an unverified account matches that email address, a fresh verification email has been processed.",
      email_delivery_configured: false,
      delivery_status: "provider_unconfigured",
    });
    await user.click(screen.getByRole("button", { name: /resend verification email/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /email delivery is not configured in this environment/i,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    resendSpy.mockResolvedValueOnce({
      message:
        "If an unverified account matches that email address, a fresh verification email has been processed.",
      email_delivery_configured: true,
      delivery_status: "delivery_failed",
    });
    await user.click(screen.getByRole("button", { name: /resend verification email/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /we could not deliver the verification email right now/i,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    resendSpy.mockResolvedValueOnce({
      message:
        "If an unverified account matches that email address, a fresh verification email has been processed.",
      email_delivery_configured: true,
      delivery_status: "sent",
    });
    await user.click(screen.getByRole("button", { name: /resend verification email/i }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      /verification email was accepted by our email provider/i,
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("displays delivery failure alert on forgot-password when provider rejects delivery", async () => {
    const user = userEvent.setup({ delay: null });
    vi.spyOn(apiClient, "forgotPasswordRequest").mockResolvedValue({
      message:
        "If an active account matches that email address, password reset instructions have been processed.",
      email_delivery_configured: true,
      delivery_status: "delivery_failed",
    });

    render(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText(/work email/i), "elena@northstar.example");
    await user.click(screen.getByRole("button", { name: /send reset instructions/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /we could not deliver the password reset email right now/i,
    );
  });
});
