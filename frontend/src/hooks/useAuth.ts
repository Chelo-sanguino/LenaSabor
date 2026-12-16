import { useCallback, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMeRequest, loginRequest, type UserMe } from "../api/auth";

const ACCESS_TOKEN_KEY = "lena_sabor_access_token";
const REFRESH_TOKEN_KEY = "lena_sabor_refresh_token";

export function useAuth() {
  const queryClient = useQueryClient();
  const [accessToken, setAccessToken] = useState<string | null>(() =>
    localStorage.getItem(ACCESS_TOKEN_KEY),
  );

  const meQuery = useQuery<UserMe>({
    queryKey: ["auth-me", accessToken],
    queryFn: () => fetchMeRequest(accessToken!),
    enabled: Boolean(accessToken),
    retry: false,
  });

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await loginRequest(email, password);
      localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
      localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
      setAccessToken(tokens.access_token);
      await queryClient.invalidateQueries({ queryKey: ["auth-me"] });
    },
    [queryClient],
  );

  const logout = useCallback(() => {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    setAccessToken(null);
    queryClient.removeQueries({ queryKey: ["auth-me"] });
  }, [queryClient]);

  const isAuthenticated = Boolean(accessToken) && Boolean(meQuery.data) && !meQuery.isError;

  return {
    user: meQuery.data ?? null,
    isAuthenticated,
    isLoading: Boolean(accessToken) && meQuery.isLoading,
    login,
    logout,
  };
}
