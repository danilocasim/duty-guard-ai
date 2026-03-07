import api from "./api";

export interface AuthResponse {
  access_token: string;
  token_type: string;
}

interface MeUser {
  id: string;
  email: string;
  role: string;
  hospital_id: string | null;
}

interface MeResponse {
  user: MeUser;
}

/**
 * Fetch /me and persist the hospital_id for use across the app.
 * Called automatically after login/register.
 */
async function syncHospitalId(): Promise<void> {
  try {
    const res = await api.get<MeResponse>("/me");
    const hid = res.data.user?.hospital_id;
    if (hid) {
      localStorage.setItem("hospital_id", hid);
    }
  } catch {
    // non-fatal — pages will fall back gracefully
  }
}

export async function login(email: string, password: string): Promise<void> {
  const response = await api.post<AuthResponse>("/auth/login", { email, password });
  localStorage.setItem("auth_token", response.data.access_token);
  await syncHospitalId();
}

export async function register(
  email: string,
  password: string,
  role: "ADMIN" | "IT_STAFF" | "DOCTOR",
  hospital_id: string,
  doctor_id?: string
): Promise<void> {
  const response = await api.post<AuthResponse>("/auth/register", {
    email,
    password,
    role,
    hospital_id,
    doctor_id,
  });
  localStorage.setItem("auth_token", response.data.access_token);
  await syncHospitalId();
}

export function logout(): void {
  localStorage.removeItem("auth_token");
  localStorage.removeItem("hospital_id");
}

export function isAuthenticated(): boolean {
  return Boolean(localStorage.getItem("auth_token"));
}

/**
 * Return the hospital_id stored after login.
 * Every page should call this instead of hardcoding a UUID.
 */
export function getHospitalId(): string {
  return localStorage.getItem("hospital_id") ?? "";
}
