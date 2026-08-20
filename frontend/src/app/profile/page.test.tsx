import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { getProfile, updateProfile } from "@/lib/profileApi";
import type { CandidateProfile } from "@/lib/types";

import ProfilePage from "./page";

jest.mock("@/lib/profileApi");

const mockedGetProfile = getProfile as jest.MockedFunction<typeof getProfile>;
const mockedUpdateProfile = updateProfile as jest.MockedFunction<typeof updateProfile>;

const baseProfile: CandidateProfile = {
  id: "11111111-1111-1111-1111-111111111111",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  first_name: null,
  middle_name: null,
  last_name: null,
  preferred_name: null,
  email: null,
  phone: null,
  date_of_birth: null,
  gender: null,
  nationality: null,
  location: null,
  address: null,
  permanent_address: null,
  city: null,
  state: null,
  country: null,
  postal_code: null,
  github: null,
  linkedin: null,
  portfolio: null,
  leetcode: null,
  hackerrank: null,
  kaggle: null,
  preferred_roles: [],
  preferred_locations: [],
  remote_preference: null,
  relocation_preference: null,
  work_authorization: null,
  availability: null,
  earliest_joining_date: null,
  notice_period: null,
  preferred_duration: null,
  notice_period_days: null,
  notice_period_unit: null,
  immediate_joiner: null,
  preferred_start_time: null,
  expected_salary: null,
  expected_stipend: null,
  current_compensation: null,
  currency: null,
  salary_flexible: null,
  short_term_goal: null,
  long_term_goal: null,
  preferred_career_paths: [],
  areas_of_interest: [],
};

describe("ProfilePage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
  });

  it("shows a loading state, then renders the profile form sections", async () => {
    mockedGetProfile.mockResolvedValue(baseProfile);

    render(<ProfilePage />);

    expect(screen.getByTestId("profile-loading")).toBeInTheDocument();

    expect(await screen.findByText("Personal Information")).toBeInTheDocument();
    expect(screen.getByText("Links")).toBeInTheDocument();
    expect(screen.getByText("Job Preferences")).toBeInTheDocument();
    expect(screen.getByText("Knowledge Base")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Education" })).toHaveAttribute(
      "href",
      "/education",
    );
  });

  it("saves edited fields and shows a confirmation", async () => {
    mockedGetProfile.mockResolvedValue(baseProfile);
    mockedUpdateProfile.mockResolvedValue({ ...baseProfile, first_name: "Ada" });

    render(<ProfilePage />);
    await screen.findByText("Personal Information");

    fireEvent.change(screen.getByLabelText("First name"), {
      target: { value: "Ada" },
    });
    fireEvent.click(screen.getByRole("button", { name: /save profile/i }));

    await waitFor(() => expect(mockedUpdateProfile).toHaveBeenCalledTimes(1));
    expect(mockedUpdateProfile.mock.calls[0][0].first_name).toBe("Ada");
    expect(await screen.findByText("Saved")).toBeInTheDocument();
  });

  it("shows an error state when the profile fails to load", async () => {
    mockedGetProfile.mockRejectedValue(new Error("network down"));

    render(<ProfilePage />);

    expect(await screen.findByTestId("profile-error")).toHaveTextContent(
      "network down",
    );
  });

  it("shows an error message when saving fails", async () => {
    mockedGetProfile.mockResolvedValue(baseProfile);
    mockedUpdateProfile.mockRejectedValue(new Error("save failed"));

    render(<ProfilePage />);
    await screen.findByText("Personal Information");

    fireEvent.click(screen.getByRole("button", { name: /save profile/i }));

    expect(await screen.findByText("save failed")).toBeInTheDocument();
  });
});
