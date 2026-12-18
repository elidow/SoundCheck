/* SpotifyWebApi */

import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';

const CLIENT_ID = process.env.REACT_APP_SPOTIFY_CLIENT_ID;
const SCOPES = "user-read-private user-read-email playlist-read-private user-top-read user-library-read user-read-recently-played";
const TOKEN_ENDPOINT = "https://accounts.spotify.com/api/token";

const LOCAL_STORAGE_KEYS = {
    ACCESS_TOKEN: "spotify_access_token",
    REFRESH_TOKEN: "spotify_refresh_token",
    TOKEN_TIMESTAMP: "spotify_token_timestamp",
    CODE_VERIFIER: "spotify_code_verifier",
    AUTH_STATE: "spotify_auth_state",
};

const getRedirectUri = () => {
    if (typeof window !== "undefined") {
        return new URL("/callback.html", window.location.origin).toString();
    }

    return process.env.REACT_APP_SPOTIFY_REDIRECT_URI || "http://localhost:3000/callback.html";
};

let authRedirectPending = false;
let authExchangeInProgress = false;

const clearStoredSpotifyAuth = (setAccessTokenFn = null) => {
    Object.values(LOCAL_STORAGE_KEYS).forEach((key) => localStorage.removeItem(key));
    if (typeof setAccessTokenFn === "function") {
        setAccessTokenFn(null);
    }
};

const setAuthRedirectPending = () => {
    authRedirectPending = true;
};

const clearAuthRedirectPending = () => {
    authRedirectPending = false;
};

const isAuthRedirectPending = () => authRedirectPending;

const setAuthExchangeInProgress = () => {
    authExchangeInProgress = true;
};

const clearAuthExchangeInProgress = () => {
    authExchangeInProgress = false;
};

const isAuthExchangeInProgress = () => authExchangeInProgress;

const isInvalidGrantError = (err) => {
    const error = err?.response?.data?.error || err?.response?.data?.error_description || err?.message || "";
    return typeof error === "string" && /invalid_grant/i.test(error);
};

const isInsufficientScopeError = (err) => {
    const error = [
        err?.response?.data?.error?.message,
        err?.response?.data?.error_description,
        err?.response?.data?.error,
        err?.message,
    ].filter(Boolean).join(" ").toLowerCase();

    return err?.response?.status === 403 && /insufficient|scope/i.test(error);
};

const clearStoredSpotifyAuth = (setAccessTokenFn = null) => {
    Object.values(LOCAL_STORAGE_KEYS).forEach((key) => localStorage.removeItem(key));
    if (typeof setAccessTokenFn === "function") {
        setAccessTokenFn(null);
    }
};

const isInvalidGrantError = (err) => {
    const error = err?.response?.data?.error || err?.response?.data?.error_description || err?.message || "";
    return typeof error === "string" && /invalid_grant/i.test(error);
};

/*
 * generateCodeVerifier
 * Given an integer (length), returns a string that represents a generated code verifier of given length
 * This code verifier is a high-entropy cryptographic random string with a length between 43 and 128 characters (Aa1_.-`)
 */
const generateCodeVerifier = (length) => {
    const possible = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
    const values = crypto.getRandomValues(new Uint8Array(length));
    return values.reduce((acc, x) => acc + possible[x % possible.length], "");
};

const generateRandomState = (length = 16) => {
    const possible = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
    const values = crypto.getRandomValues(new Uint8Array(length));
    return values.reduce((acc, x) => acc + possible[x % possible.length], "");
};

/* 
 * generateCodeChallenge
 * Given a string (code verifier), returns a string that represents a generates code challenge
 * First, the code verifier is hashed using a SHA256 algorithm. The result is a digest to be used for the user authorization request
 * Then, the digest is encoded to the base64 version. The result is the code challenge to be returned
 */
const generateCodeChallenge = async (verifier) => {
    const encoder = new TextEncoder();
    const data = encoder.encode(verifier);
    const digest = await window.crypto.subtle.digest("SHA-256", data);
    return btoa(String.fromCharCode(...new Uint8Array(digest)))
        .replace(/\+/g, '-')
        .replace(/\//g, '_')
        .replace(/=+$/, ''); // Base64 URL encode
};

/* 
 * isTokenExpired
 * Returns whether the locally stored access token has expired or not
 */
const isTokenExpired = () => {
    const timestamp = localStorage.getItem(LOCAL_STORAGE_KEYS.TOKEN_TIMESTAMP);
    if (!timestamp) return true;
    const elapsed = (Date.now() - parseInt(timestamp)) / 1000; // in seconds
    return elapsed > 3600; // token expires in 1 hour
};

/*
 * useSpotifyWebApi
 * Custom react hook used to interact with Spotify Web API directly
 * Authorization Code with PKCE flow for secure data retrieval:
 * - Generate random string (code verifier) and hashes it (PKCE code challenge).
 * - Request user authorization given verifier/PCKE code challenge. App will redirect to Spotify Authroization Login Page
 * - User grants permission. App will redirect to redirect uri with authroization code
 * - Fetch valid access given authorization code
 */
const useSpotifyWebApi = () => {
    const [accessToken, setAccessToken] = useState(localStorage.getItem(LOCAL_STORAGE_KEYS.ACCESS_TOKEN));

    /*
     * initiateUserAuthorization
     * Requests user authorization and retrieves authroization code
     */
    const initiateUserAuthorization = async() => {
        if (isAuthRedirectPending() || isAuthExchangeInProgress() || window.location.pathname === "/callback.html") {
            console.warn("Spotify authorization already in progress; skipping duplicate redirect.");
            return;
        }

        // Generate code verifier and code challenge
        const codeVerifier = generateCodeVerifier(64);
        const state = generateRandomState(16);
        localStorage.setItem(LOCAL_STORAGE_KEYS.CODE_VERIFIER, codeVerifier);
        localStorage.setItem(LOCAL_STORAGE_KEYS.AUTH_STATE, state);
        const codeChallenge = await generateCodeChallenge(codeVerifier);

        // Create a new URL object for authorization (do NOT reuse AUTH_URL globally)
        const authUrl = new URL("https://accounts.spotify.com/authorize");
        const redirectUri = getRedirectUri();

        authUrl.searchParams.append("client_id", CLIENT_ID);
        authUrl.searchParams.append("response_type", "code");
        authUrl.searchParams.append("redirect_uri", redirectUri);
        authUrl.searchParams.append("scope", SCOPES);
        authUrl.searchParams.append("code_challenge_method", "S256");
        authUrl.searchParams.append("code_challenge", codeChallenge);
        authUrl.searchParams.append("state", state);

        setAuthRedirectPending();
        console.log("Redirecting to Spotify for authorization:", authUrl.toString());
        window.location.assign(authUrl.toString());
    };

    /*
     * fetchAccessToken
     * Given authorization code, fetch valid access token
     */
    const fetchAccessToken = useCallback(async (code) => {
        if (isAuthExchangeInProgress()) {
            console.warn("Spotify token exchange already in progress; skipping duplicate callback handling.");
            return;
        }

        setAuthExchangeInProgress();

        // Retrieve and confirm code verifier
        const codeVerifier = localStorage.getItem(LOCAL_STORAGE_KEYS.CODE_VERIFIER);
        const expectedState = localStorage.getItem(LOCAL_STORAGE_KEYS.AUTH_STATE);
        const receivedState = new URLSearchParams(window.location.search).get("state");

        if (!codeVerifier) {
            console.warn("No code verifier found in localStorage");
            clearStoredSpotifyAuth(() => setAccessToken(null));
            clearAuthExchangeInProgress();
            clearAuthRedirectPending();
            return initiateUserAuthorization();
        }

        if (expectedState && receivedState && expectedState !== receivedState) {
            console.warn("Spotify auth state mismatch; restarting authorization flow.");
            clearStoredSpotifyAuth(() => setAccessToken(null));
            clearAuthExchangeInProgress();
            clearAuthRedirectPending();
            return initiateUserAuthorization();
        }

        try {
            // Fetch access token
            const response = await axios.post(TOKEN_ENDPOINT, new URLSearchParams({
                client_id: CLIENT_ID,
                grant_type: "authorization_code",
                code: code,
                redirect_uri: getRedirectUri(),
                code_verifier: codeVerifier
            }), { headers: { "Content-Type": "application/x-www-form-urlencoded" } });
            
            // Store access token
            const { access_token, refresh_token } = response.data;
            setAccessToken(access_token);
            localStorage.setItem(LOCAL_STORAGE_KEYS.ACCESS_TOKEN, access_token);
            localStorage.setItem(LOCAL_STORAGE_KEYS.REFRESH_TOKEN, refresh_token);
            localStorage.setItem(LOCAL_STORAGE_KEYS.TOKEN_TIMESTAMP, Date.now().toString());

            // Remove code verifier now that it's used
            localStorage.removeItem(LOCAL_STORAGE_KEYS.CODE_VERIFIER);
            localStorage.removeItem(LOCAL_STORAGE_KEYS.AUTH_STATE);
            clearAuthRedirectPending();
            clearAuthExchangeInProgress();

            // Redirect to app
            window.history.replaceState({}, document.title, "/playlists");
        } catch (err) {
            if (isInvalidGrantError(err)) {
                console.warn("Invalid grant error during token exchange; clearing stored auth and reauthorizing.");
                clearStoredSpotifyAuth(() => setAccessToken(null));
                clearAuthRedirectPending();
                clearAuthExchangeInProgress();
                return initiateUserAuthorization();
            }
            console.error("Failed to request user authentication:", err.response ? err.response.data : err.message);
            clearAuthExchangeInProgress();
        }
    }, []);

    /*
     * refreshAccessToken
     * Refreshes access token
     */
    const refreshAccessToken = useCallback(async () => {
        // Retrieve refresh token and confirm (request user authroization otherwise)
        const refreshToken = localStorage.getItem(LOCAL_STORAGE_KEYS.REFRESH_TOKEN);
        if (!refreshToken) {
            console.warn("No refresh token found in local storage");
            clearStoredSpotifyAuth(() => setAccessToken(null));
            clearAuthRedirectPending();
            clearAuthExchangeInProgress();
            return initiateUserAuthorization();
        }

        try {
            // Fetch new access token
            const response = await axios.post(TOKEN_ENDPOINT, new URLSearchParams({
                grant_type: "refresh_token",
                refresh_token: refreshToken,
                client_id: CLIENT_ID
            }), { headers: { "Content-Type": "application/x-www-form-urlencoded" }});

            // Store new access token
            const { access_token, refresh_token: newRefreshToken } = response.data;
            setAccessToken(access_token);
            localStorage.setItem(LOCAL_STORAGE_KEYS.ACCESS_TOKEN, access_token);
            if (newRefreshToken) {
                localStorage.setItem(LOCAL_STORAGE_KEYS.REFRESH_TOKEN, newRefreshToken);
            }
            localStorage.setItem(LOCAL_STORAGE_KEYS.TOKEN_TIMESTAMP, Date.now().toString());
            return access_token;
        } catch (err) {
            console.warn("Failed to refresh token, logging in again...", err);
            clearStoredSpotifyAuth(() => setAccessToken(null));
            clearAuthRedirectPending();
            clearAuthExchangeInProgress();
            return initiateUserAuthorization();
        }
    }, []);

    // NOTE: IF YOU HAVE AN AUTHENTICATION ISSUE, FORCE REAUTHORIZATION:
    // 1. UNCOMMENT THIS FUNCTION
    // 2. CALL forceReauth() in the first elseIf block
    // 3. Call fetchAccassToken in the elseIf block
    // 4. Revert
    // OR
    // Check into feature/common-scores branch and check back into current later
    // const forceReauth = useCallback(() => {
    //     console.log("Forcing Spotify reauthorization – clearing stored tokens...");
    //     Object.values(LOCAL_STORAGE_KEYS).forEach(key => localStorage.removeItem(key));
    //     initiateUserAuthorization();
    // }, []);

    /*
     * useEffect
     * Handle logic on load to fetch or refresh access token
     */
    useEffect(() => {
        // Check if the URL contains the 'code' parameter
        const params = new URLSearchParams(window.location.search);
        const code = params.get("code");
        const accessToken = localStorage.getItem(LOCAL_STORAGE_KEYS.ACCESS_TOKEN);

        if (window.location.pathname === "/callback.html") {
            clearAuthRedirectPending();
        }

        if (isAuthRedirectPending() || isAuthExchangeInProgress()) {
            return;
        }

        // If we have a callback code, exchange it for a token.
        if (code) {
            fetchAccessToken(code);
            return;
        }

        // If we already have a usable token, keep using it. Otherwise try a refresh,
        // and fall back to a full login redirect if that is not possible.
        if (accessToken && !isTokenExpired()) {
            setAccessToken(accessToken);
            return;
        }

        const refreshToken = localStorage.getItem(LOCAL_STORAGE_KEYS.REFRESH_TOKEN);
        if (refreshToken) {
            refreshAccessToken();
        } else {
            initiateUserAuthorization();
        }
    }, [fetchAccessToken, refreshAccessToken]);

    /*
     * fetchPlaylists
     * Given an access token, fetch all playlists from a user's account
     */
    const fetchPlaylists = useCallback(async () => {
        // Validate access token
        if (!accessToken) {
            console.log("No access token found for playlists");
            return [];
        }

        const maxRetries = 3;
        let requestAccessToken = accessToken;

        for (let attempt = 0; attempt < maxRetries; attempt += 1) {
            try {
                // Fetch playlists with pagination
                let playlists = [];
                let nextUrl = "https://api.spotify.com/v1/me/playlists";

                while (nextUrl) {
                    const response = await axios.get(nextUrl, {
                        headers: { Authorization: `Bearer ${requestAccessToken}` },
                        params: { limit: "50", offset: "0" }
                    });

                    playlists = [...playlists,
                        ...response.data.items.filter(item => item.owner.display_name === "eliasjohnsondow" &&
                            !item.name.includes("On Repeat 🎧"))];
                    nextUrl = response.data.next;
                }
                console.log("SpotifyWebApi: Playlists: ", playlists);
                return playlists;
            } catch (err) {
                const status = err?.response?.status;
                const shouldRetry = status === 429 || status === 500 || status === 502 || status === 503 || status === 504;

                if (status === 401) {
                    console.warn("Access token expired. Refreshing access token");
                    const refreshedAccessToken = await refreshAccessToken();
                    if (refreshedAccessToken) requestAccessToken = refreshedAccessToken;
                    continue;
                }

                if (shouldRetry && attempt < maxRetries - 1) {
                    const delayMs = 1000 * (attempt + 1);
                    console.warn(`Spotify playlists request failed with ${status}; retrying in ${delayMs}ms...`, err);
                    await new Promise((resolve) => setTimeout(resolve, delayMs));
                    continue;
                }

                console.error("Spotify Web Api failed to fetch playlists:", err);
                throw err;
            }
        }

        return [];
    }, [accessToken, refreshAccessToken]);

    /*
     * fetchPlaylistSongs
     * Given an access token and a playlist id, fetch all songs a user account's playlist
     */
    const fetchPlaylistSongs = useCallback(async (playlistId) => {
        // Validate access token
        if (!accessToken) {
            console.log(`No access token found for playlist ${playlistId}`);
            return [];
        }

        const maxRetries = 3;

        for (let attempt = 0; attempt < maxRetries; attempt += 1) {
            try {
                // Fetch playlist songs with pagination
                let playlistSongs = [];
                let nextUrl = `https://api.spotify.com/v1/playlists/${playlistId}/tracks`;

                while (nextUrl) {
                    const response = await axios.get(nextUrl, {
                        headers: { Authorization: `Bearer ${accessToken}` }
                    });

                    playlistSongs = [...playlistSongs, ...response.data.items];
                    nextUrl = response.data.next;
                }

                console.log(`SpotifyWebApi: Playlist Songs for ${playlistId}:`, playlistSongs);
                return playlistSongs;
            } catch (err) {
                const status = err?.response?.status;
                const shouldRetry = status === 429 || status === 500 || status === 502 || status === 503 || status === 504;

                if (status === 401) {
                    console.warn("Access token expired. Refreshing access token");
                    await refreshAccessToken();
                    continue;
                }

                if (isInsufficientScopeError(err)) {
                    console.warn("Spotify token is missing required scopes. Restarting authorization.");
                    clearStoredSpotifyAuth(() => setAccessToken(null));
                    clearAuthRedirectPending();
                    clearAuthExchangeInProgress();
                    await initiateUserAuthorization();
                    return [];
                }

                if (shouldRetry && attempt < maxRetries - 1) {
                    const delayMs = 1000 * (attempt + 1);
                    console.warn(`Spotify playlist songs request failed with ${status}; retrying in ${delayMs}ms...`, err);
                    await new Promise((resolve) => setTimeout(resolve, delayMs));
                    continue;
                }

                console.error(`Spotify Web Api failed to fetch playlists songs for ${playlistId}:`, err);
                throw err;
            }
        }

        return [];
    }, [accessToken, refreshAccessToken]);

    /*
     * fetchTopSongs
     * Given an access token and a time range variable, fetch the top songs for a user account within that time range
     * Default 1 page
     */
    const fetchTopSongs = useCallback(async (timeRange, pages=1) => {
        // Validate access token
        if (!accessToken) {
            console.log(`No access token found for call to get ${timeRange} tracks`);
            return [];
        }

        const maxRetries = 3;

        for (let attempt = 0; attempt < maxRetries; attempt += 1) {
            try {
                // Fetch playlist songs with pagination
                let topSongs = [];
                let nextUrl = `https://api.spotify.com/v1/me/top/tracks`;
                let i = 0;

                while (nextUrl && i < pages) {
                    const response = await axios.get(nextUrl, {
                        headers: { Authorization: `Bearer ${accessToken}` },
                        params: { time_range: timeRange, limit: "50", offset: "0" }
                    });

                    topSongs = [...topSongs, ...response.data.items];
                    nextUrl = response.data.next;
                    i += 1;
                }

                console.log(`SpotifyWebApi: Top Songs for ${timeRange} tracks:`, topSongs);
                return topSongs;
            } catch (err) {
                const status = err?.response?.status;
                const shouldRetry = status === 429 || status === 500 || status === 502 || status === 503 || status === 504;

                if (status === 401) {
                    console.warn("Access token expired. Refreshing access token");
                    await refreshAccessToken();
                    continue;
                }

                if (isInsufficientScopeError(err)) {
                    console.warn("Spotify token is missing required scopes. Restarting authorization.");
                    clearStoredSpotifyAuth(() => setAccessToken(null));
                    clearAuthRedirectPending();
                    clearAuthExchangeInProgress();
                    await initiateUserAuthorization();
                    return [];
                }

                if (shouldRetry && attempt < maxRetries - 1) {
                    const delayMs = 1000 * (attempt + 1);
                    console.warn(`Spotify top-songs request failed with ${status}; retrying in ${delayMs}ms...`, err);
                    await new Promise((resolve) => setTimeout(resolve, delayMs));
                    continue;
                }

                console.error(`Spotify Web Api failed to fetch top songs for ${timeRange} tracks:`, err);
                throw err;
            }
        }

        return [];
    }, [accessToken, refreshAccessToken]);

    /*
     * fetchSavedSongs
     * Given an access token, fetch the user's saved songs (Liked)
     * Default 20 pages
     */
    const fetchSavedSongs = useCallback(async (maxPages=62) => {
        // Validate access token
        if (!accessToken) {
            console.log(`No access token found for call to get saved songs`);
            return [];
        }

        const maxRetries = 3;

        for (let attempt = 0; attempt < maxRetries; attempt += 1) {
            try {
                // Fetch saved songs with pagination
                let savedSongs = [];
                let nextUrl = `https://api.spotify.com/v1/me/tracks`;
                let i = 0;

                while (nextUrl && i < maxPages) {
                    const response = await axios.get(nextUrl, {
                        headers: { Authorization: `Bearer ${accessToken}` },
                        params: { limit: "50", offset: "0" }
                    });

                    savedSongs = [...savedSongs, ...response.data.items];
                    nextUrl = response.data.next;
                    i += 1;
                }

                console.log(`SpotifyWebApi: Saved Songs:`, savedSongs);
                return savedSongs;
            } catch (err) {
                const status = err?.response?.status;
                const shouldRetry = status === 429 || status === 500 || status === 502 || status === 503 || status === 504;

                if (status === 401) {
                    console.warn("Access token expired. Refreshing access token");
                    await refreshAccessToken();
                    continue;
                }

                if (isInsufficientScopeError(err)) {
                    console.warn("Spotify token is missing required scopes. Restarting authorization.");
                    clearStoredSpotifyAuth(() => setAccessToken(null));
                    clearAuthRedirectPending();
                    clearAuthExchangeInProgress();
                    await initiateUserAuthorization();
                    return [];
                }

                if (shouldRetry && attempt < maxRetries - 1) {
                    const delayMs = 1000 * (attempt + 1);
                    console.warn(`Spotify saved-songs request failed with ${status}; retrying in ${delayMs}ms...`, err);
                    await new Promise((resolve) => setTimeout(resolve, delayMs));
                    continue;
                }

                console.error(`Spotify Web Api failed to fetch saved songs:`, err);
                throw err;
            }
        }

        return [];
    }, [accessToken, refreshAccessToken]);

    /*
     * fetchRecentlyPlayedSongs
     * Given an access token, fetch the user's recently played songs
     */
    const fetchRecentlyPlayedSongs = useCallback(async () => {
        // Validate access token
        if (!accessToken) {
            console.log(`No access token found for call to get recently played songs`);
            return [];
        }

        const maxRetries = 3;

        for (let attempt = 0; attempt < maxRetries; attempt += 1) {
            try {
                // Fetch recently played songs with pagination
                let recentlyPlayedSongs = [];
                let url = `https://api.spotify.com/v1/me/player/recently-played`;

                const response = await axios.get(url, {
                    headers: { Authorization: `Bearer ${accessToken}` },
                    params: { limit: "50" }
                });

                recentlyPlayedSongs = [...recentlyPlayedSongs, ...response.data.items];

                console.log(`SpotifyWebApi: Recently Played Songs:`, recentlyPlayedSongs);
                return recentlyPlayedSongs;
            } catch (err) {
                const status = err?.response?.status;
                const shouldRetry = status === 429 || status === 500 || status === 502 || status === 503 || status === 504;

                if (status === 401) {
                    console.warn("Access token expired. Refreshing access token");
                    await refreshAccessToken();
                    continue;
                }

                if (isInsufficientScopeError(err)) {
                    console.warn("Spotify token is missing required scopes. Restarting authorization.");
                    clearStoredSpotifyAuth(() => setAccessToken(null));
                    clearAuthRedirectPending();
                    clearAuthExchangeInProgress();
                    await initiateUserAuthorization();
                    return [];
                }

                if (shouldRetry && attempt < maxRetries - 1) {
                    const delayMs = 1000 * (attempt + 1);
                    console.warn(`Spotify recently-played request failed with ${status}; retrying in ${delayMs}ms...`, err);
                    await new Promise((resolve) => setTimeout(resolve, delayMs));
                    continue;
                }

                console.error(`Spotify Web Api failed to fetch recently played songs:`, err);
                throw err;
            }
        }

        return [];
    }, [accessToken, refreshAccessToken]);

    /*
     * fetchUserProfile
     * Given an access token, fetch the user's profile information
     */
    const fetchUserProfile = useCallback(async () => {
        // Validate access token
        if (!accessToken) {
            console.log(`No access token found for call to get user profile`);
            return null;
        }

        try {
            const response = await axios.get(`https://api.spotify.com/v1/me`, {
                headers: { Authorization: `Bearer ${accessToken}` }
            });

            console.log(`SpotifyWebApi: User Profile:`, response.data)
            return response.data;
        } catch (err) {
            console.error(`Spotify Web Api failed to fetch user profile:`, err);
            if (err.response && err.response.status === 401) {
                console.warn("Access token expired. Refreshing access token");
                await refreshAccessToken();
            }
            if (isInsufficientScopeError(err)) {
                console.warn("Spotify token is missing required scopes. Restarting authorization.");
                clearStoredSpotifyAuth(() => setAccessToken(null));
                clearAuthRedirectPending();
                clearAuthExchangeInProgress();
                await initiateUserAuthorization();
            }
            return null;
        }
    }, [accessToken, refreshAccessToken]);

    return { fetchPlaylists, fetchPlaylistSongs, fetchSavedSongs, fetchTopSongs, fetchRecentlyPlayedSongs, fetchUserProfile }
}

export default useSpotifyWebApi;