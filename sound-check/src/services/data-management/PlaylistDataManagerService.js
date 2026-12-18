/* PlaylistDataManagerService */

import SpotifyWebService from '../spotify/SpotifyWebService';
import useCalculatePlaylistStatsService from '../analytics/CalculatePlaylistStatsService';
import useCalculatePlaylistScoresService from '../analytics/CalculatePlaylistScoresService';

const LAST_PLAYED_DATES_KEY = 'spotify_last_played_dates';
const getDefaultLastPlayedDate = () => {
    const date = new Date();
    date.setFullYear(date.getFullYear() - 1);
    date.toLocaleDateString('fr-CA', { year: 'numeric', month: '2-digit', day: '2-digit' });
    date.setHours(12, 0, 0, 0);
    return date.toISOString();
};

/*
 * PlaylistDataManagerService
 * Functional component to manage all relevant playlist data and statistics
 */
const PlaylistDataManagerService = () => {
    const { retrievePlaylistsAndSongs, getPlaylistSongs } = SpotifyWebService();
    const { calculateSongTimeRangePercentage, calculateAverageSongDateAdded,
            calculateMostPlayedByTimeRangePercentage, calculateSavedSongPercentage, calculateLastPlayedDate,
            calculateAverageSongReleaseDate, calculateAverageSongPopularity,
            calculateMostFrequentArtist, calculateArtistDiversity,
            calculateAverageSongDuration,
            calculateSongDurationVariance, calculateSongReleaseDateVariance } = useCalculatePlaylistStatsService();
    const {
        // Maintenance
        calculateSongCountScore, calculateTwoYearOldPercentageScore, calculateAvgSongAddedDateScore,
        calculateLastSongAddedDateScore, calculateTotalMaintenanceScore,
        // User Relevance
        calculateLastPlayedDateScore, calculateShortTermMostPlayedPercentageScore, calculateMediumTermMostPlayedPercentageScore,
        calculateLongTermMostPlayedPercentageScore, calculateSavedSongPercentageScore, calculateTotalUserRelevanceScore,
        // General Relevance
        calculateAvgSongReleaseDateScore, calculateAvgSongPopularityScore, calculateTotalGeneralRelevanceScore,
        // Artist Diversity
        calculateArtistDiversityScore, calculateTotalArtistDiversityScore,
        // Song Likeness
        calculateSongDurationVarianceScore, calculateSongReleaseDateVarianceScore, calculateTotalSongLikenessScore,
        // Total Score
        calculateTotalScore, calculateTotalScoreGrade } = useCalculatePlaylistScoresService();

    /*
     * addSavedSongs
     * Marks songs that are saved in user's library
     */
    const addSavedSongs = (playlistSongs, savedSongs) => {
        for (let playlistId in playlistSongs) {
            playlistSongs[playlistId] = playlistSongs[playlistId].map(song => ({
                ...song,
                isSaved: savedSongs.some(savedSong => savedSong.track.id === song.track.id)
            }));
        }
    };

    /*
     * addTopSongs
     * Marks songs that are in short/medium/long_term top songs
     */
    const addTopSongs = (playlistSongs, topSongs) => {
        for (let playlistId in playlistSongs) {
            playlistSongs[playlistId] = playlistSongs[playlistId].map(song => ({
                ...song,
                isTopShortTerm: topSongs["short_term"].some(topSong => topSong.id === song.track.id),
                isTopMediumTerm: topSongs["medium_term"].some(topSong => topSong.id === song.track.id),
                isTopLongTerm: topSongs["long_term"].some(topSong => topSong.id === song.track.id)
            }));
        }
    };

    /*
     * getDates
     * Retrieve relevate dates
     */
    const getDates = () => {
        // Initialize dates
        const today = new Date();
        const zeroDaysAgo = today;
        const sixMonthsAgo = new Date(today.getFullYear(), today.getMonth() - 6, today.getDate());
        const twoYearsAgo = new Date(today.getFullYear() - 2, today.getMonth(), today.getDate());

        // Format and return dates
        const formatDate = (date) =>
            date.toLocaleDateString("fr-CA", { year: "numeric", month: "2-digit", day: "2-digit" });

        return {
            zeroDaysAgo: formatDate(zeroDaysAgo),
            sixMonthsAgo: formatDate(sixMonthsAgo),
            twoYearsAgo: formatDate(twoYearsAgo),
            twoThousandNewYears: "2000-01-01",
        };
    };

    /*
     * withSongs
     * Utility wrapper that calculates stats with non-empty song lists
     */
    const withSongs = (songs, fn) => {
        return songs.length > 0 ? fn(songs) : "N/A";
    };

    const updateLastPlayedDates = (playlists, playlistSongs, recentlyPlayedSongs) => {
        let savedDates = [];
        try {
            const storedValue = localStorage.getItem(LAST_PLAYED_DATES_KEY);
            const parsedValue = storedValue ? JSON.parse(storedValue) : [];
            if (parsedValue.length === 0) console.log("Parsed Value is null")
            if (Array.isArray(parsedValue)) savedDates = parsedValue;
        } catch (error) {
            console.warn('Unable to read stored last played dates', error);
        }

        if (playlists.length === 0 && savedDates.length > 0) {
            console.warn('No playlists returned; preserving stored last played dates');
            return savedDates;
        }

        const savedDatesByPlaylistId = new Map(
            savedDates
                .filter(entry => entry?.playlistId)
                .map(entry => [entry.playlistId, entry])
        );

        const updatedDates = playlists.map(playlist => {
            const previousEntry = savedDatesByPlaylistId.get(playlist.id);
            console.log('Last-played lookup', {
                origin: window.location.origin,
                playlistId: playlist.id,
                previousEntry,
            });
            const detectedDate = calculateLastPlayedDate(
                playlistSongs[playlist.id] || [], recentlyPlayedSongs
            );

            return {
                playlistId: playlist.id,
                playlistName: playlist.name,
                dateLastPlayed: detectedDate || (previousEntry
                    ? previousEntry.dateLastPlayed
                    : getDefaultLastPlayedDate()),
            };
        });

        try {
            localStorage.setItem(LAST_PLAYED_DATES_KEY, JSON.stringify(updatedDates));
        } catch (error) {
            console.warn('Unable to store last played dates', error);
        }

        return updatedDates;
    };

    /*
     * calculatePlaylistStats
     * Calculates all necessary playlist stats
     */
    const computePlaylistStats = (playlists, playlistSongs, topSongs, savedSongs, lastPlayedDates, dates) => {
        const stats = {};
        const lastPlayedDatesByPlaylistId = new Map(
            lastPlayedDates.map(entry => [entry.playlistId, entry.dateLastPlayed])
        );

        playlists.forEach((playlist) => {
            const songs = playlistSongs[playlist.id] || [];
            stats[playlist.id] = {
                maintenance: {
                    totalSongs: songs.length,
                    oldSongsPercentage: withSongs(songs, (s) => calculateSongTimeRangePercentage(s, dates.twoThousandNewYears, dates.twoYearsAgo)),
                    newSongsPercentage: withSongs(songs, (s) => calculateSongTimeRangePercentage(s, dates.sixMonthsAgo, dates.zeroDaysAgo)),
                    averageAddedDate: withSongs(songs, calculateAverageSongDateAdded),
                    lastAddedDate: withSongs(songs, (s) => s[s.length - 1].added_at),
                },
                userRelevance: {
                    lastPlayedDate: lastPlayedDatesByPlaylistId.get(playlist.id),
                    topSongsShortTermPercentage: withSongs(songs, (s) => calculateMostPlayedByTimeRangePercentage(s, topSongs["short_term"])),
                    topSongsMediumTermPercentage: withSongs(songs, (s) => calculateMostPlayedByTimeRangePercentage(s, topSongs["medium_term"])),
                    topSongsLongTermPercentage: withSongs(songs, (s) => calculateMostPlayedByTimeRangePercentage(s, topSongs["long_term"])),
                    savedSongPercentage: withSongs(songs, (s) => calculateSavedSongPercentage(s, savedSongs)),
                },
                generalRelevance: {
                    averageReleaseDate: withSongs(songs, calculateAverageSongReleaseDate),
                    avgSongPopularity: withSongs(songs, calculateAverageSongPopularity),
                },
                artistStats: {
                    artistDiversity: withSongs(songs, calculateArtistDiversity),
                    topArtistSongCount: withSongs(songs, (s) => calculateMostFrequentArtist(s, true)),
                    topArtistPercentage: withSongs(songs, (s) => calculateMostFrequentArtist(s, false)),
                },
                songStats: {
                    averageSongLength: withSongs(songs, calculateAverageSongDuration),
                },
                advancedSongStats: {
                    songDurationVariance: withSongs(songs, calculateSongDurationVariance),
                    releaseDateVariance: withSongs(songs, calculateSongReleaseDateVariance)
                },
            };
        });

        return stats;
    };

    /*
     * calculatePlaylistScores
     * Calculates all necessary playlist scores
     */
    const computePlaylistScores = (playlists, playlistStats) => {
        const scores = {};

        playlists.forEach((playlist) => {
            const playlistId = playlist.id;

            // --- Maintenance Scores ---
            const totalSongsScore = calculateSongCountScore(
                playlistStats[playlistId]["maintenance"]["totalSongs"]
            );
            const oldSongsPercentageScore = calculateTwoYearOldPercentageScore(
                playlistStats[playlistId]["maintenance"]["oldSongsPercentage"]
            );
            const averageAddedDateScore = calculateAvgSongAddedDateScore(
                playlistStats[playlistId]["maintenance"]["averageAddedDate"]
            );
            const lastAddedDateScore = calculateLastSongAddedDateScore(
                playlistStats[playlistId]["maintenance"]["lastAddedDate"]
            );

            const totalMaintenanceScore = calculateTotalMaintenanceScore(
                totalSongsScore, oldSongsPercentageScore, averageAddedDateScore, lastAddedDateScore
            );

            // --- User Relevance Scores ---
            const lastPlayedDateScore = calculateLastPlayedDateScore(
                playlistStats[playlistId]["userRelevance"]["lastPlayedDate"]
            );
            const topSongsShortTermPercentageScore = calculateShortTermMostPlayedPercentageScore(
                playlistStats[playlistId]["userRelevance"]["topSongsShortTermPercentage"]
            );
            const topSongsMediumTermPercentageScore = calculateMediumTermMostPlayedPercentageScore(
                playlistStats[playlistId]["userRelevance"]["topSongsMediumTermPercentage"]
            );
            const topSongsLongTermPercentageScore = calculateLongTermMostPlayedPercentageScore(
                playlistStats[playlistId]["userRelevance"]["topSongsLongTermPercentage"]
            );
            const savedSongPercentageScore = calculateSavedSongPercentageScore(
                playlistStats[playlistId]["userRelevance"]["savedSongPercentage"]
            );

            const totalUserRelevanceScore = calculateTotalUserRelevanceScore(
                topSongsShortTermPercentageScore, topSongsMediumTermPercentageScore, topSongsLongTermPercentageScore,
                savedSongPercentageScore, lastPlayedDateScore
            );

            // --- General Relevance Scores ---
            const averageReleaseDateScore = calculateAvgSongReleaseDateScore(
                playlistStats[playlistId]["generalRelevance"]["averageReleaseDate"]
            );
            const avgSongPopularityScore = calculateAvgSongPopularityScore(
                playlistStats[playlistId]["generalRelevance"]["avgSongPopularity"]
            );

            const totalGeneralRelevanceScore = calculateTotalGeneralRelevanceScore(
                averageReleaseDateScore, avgSongPopularityScore
            );

            // --- Artist Diversity Scores ---
            const artistDiversityScore = calculateArtistDiversityScore(
                playlistStats[playlistId]["artistStats"]["artistDiversity"]
            );

            const totalArtistDiversityScore = calculateTotalArtistDiversityScore(
                artistDiversityScore
            );

            // --- Song Likeness Scores ---
            const songDurationVarianceScore = calculateSongDurationVarianceScore(
                playlistStats[playlistId]["advancedSongStats"]["songDurationVariance"]
            );

            const releaseDateVarianceScore = calculateSongReleaseDateVarianceScore(
                playlistStats[playlistId]["advancedSongStats"]["releaseDateVariance"]
            );

            const totalSongLikenessScore = calculateTotalSongLikenessScore(
                songDurationVarianceScore, releaseDateVarianceScore
            );

            const totalScore = calculateTotalScore(
                totalMaintenanceScore,
                totalUserRelevanceScore,
                totalGeneralRelevanceScore,
                totalArtistDiversityScore,
                totalSongLikenessScore
            );

            // --- Assign Scores Object ---
            scores[playlistId] = {
                maintenanceScores: {
                    totalSongsScore,
                    oldSongsPercentageScore,
                    averageAddedDateScore,
                    lastAddedDateScore,
                    totalMaintenanceScore
                },
                userRelevanceScores: {
                    topSongsShortTermPercentageScore,
                    topSongsMediumTermPercentageScore,
                    topSongsLongTermPercentageScore,
                    savedSongPercentageScore,
                    lastPlayedDateScore,
                    totalUserRelevanceScore
                },
                generalRelevanceScores: {
                    averageReleaseDateScore,
                    avgSongPopularityScore,
                    totalGeneralRelevanceScore
                },
                artistDiversityScores: {
                    artistDiversityScore,
                    totalArtistDiversityScore
                },
                songLikenessScores: {
                    songDurationVarianceScore,
                    releaseDateVarianceScore,
                    totalSongLikenessScore
                },
                totalScore,
                totalScoreGrade: calculateTotalScoreGrade(Number(totalScore))
            };
        });

        return scores;
    };


    /*
     * calculateMostPopularMedia
     * Calculates top 10 most popular artists and songs across all playlists
     */
    const calculateMostPopularMedia = (playlists, playlistSongs) => {
        const artistCount = {};
        const artistNames = {};
        const totalSongs = {};
        const songNames = {};

        playlists.forEach((pl) => {
            const songs = playlistSongs[pl.id] || [];
            songs.forEach((song) => {
                const artistId = song.track.artists[0].id;
                const artistName = song.track.artists[0].name;
                artistCount[artistId] = (artistCount[artistId] || 0) + 1;
                if (!artistNames[artistId]) {
                    artistNames[artistId] = artistName;
                }

                const songId = song.track.id;
                const songName = song.track.name;
                totalSongs[songId] = (totalSongs[songId] || 0) + 1;
                if (!songNames[songId]) {
                    songNames[songId] = songName;
                }
            });
        });

        const sortedArtists = Object.entries(artistCount)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 10);

        const sortedSongs = Object.entries(totalSongs)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 10);

        const topArtists = sortedArtists.map((entry, index) => ({
            rank: index + 1,
            name: artistNames[entry[0]] || "Unknown",
            count: entry[1]
        }));

        const topSongs = sortedSongs.map((entry, index) => ({
            rank: index + 1,
            name: songNames[entry[0]] || "Unknown",
            count: entry[1]
        }));

        return { topArtists, topSongs };
    };

    /*
     * calculateHightestTotalScoringPlaylists
     * Calculates highest total scoring playlist
     */
    const calculateHighestTotalScoringPlaylists = (playlists, playlistScores) => {
        let highestScore = -1;
        let highestScoringPlaylist = null;

        playlists.forEach((pl) => {
            const plScore = playlistScores[pl.id]?.totalScore || 0;
            if (plScore > highestScore) {
                highestScore = plScore;
                highestScoringPlaylist = pl;
            }
        });

        let highestTotalScorePlaylistResult = `${highestScoringPlaylist.name}: ${highestScore}`;

        return highestTotalScorePlaylistResult;
    };

    /*
     * calculateAverageTotalPlaylistScore
     * Calculates average total playlist score
     */
    const calculateAverageTotalPlaylistScore = (playlists, playlistScores) => {
        let totalScore = 0;

        playlists.forEach((pl) => {
            totalScore += Number(playlistScores[pl.id]?.totalScore) || 0;
        });

        return playlists.length > 0 ? (totalScore / playlists.length).toFixed(2) : "N/A";
    };

    /*
     * computeMetaStats
     * Calculates all necessary playlist meta statistics
     */
    const computeMetaStats = (playlists, playlistSongs, savedSongs, playlistScores, userProfile) => {
        const metaStats = {};
        const { topArtists, topSongs } = calculateMostPopularMedia(playlists, playlistSongs);

        metaStats["Profile Pic"] = userProfile?.images?.length > 0 ? userProfile.images[0].url : null;
        metaStats["Username"] = userProfile?.display_name || "N/A";
        metaStats["Playlist Count"] = playlists.length;
        metaStats["Saved Song Count"] = savedSongs.length;
        metaStats["Top Artists"] = topArtists;
        metaStats["Top Songs"] = topSongs;
        metaStats["Highest Total Scoring Playlist"] = calculateHighestTotalScoringPlaylists(playlists, playlistScores);
        metaStats["Average Total Scoring Playlist"] = calculateAverageTotalPlaylistScore(playlists, playlistScores);

        console.log("Meta Stats:", metaStats);

        return metaStats;
    };

    /*
     * retrievePlaylistsWithStats
     * Custom react hook used to interact with Spotify Web API client and calculate playlist statistics
     */
    const retrieveAllData = async (setLoadingMessage) => {
        try {
                const { playlists, playlistSongs, topSongs, savedSongs, recentlyPlayedSongs, userProfile } = await retrievePlaylistsAndSongs(setLoadingMessage);
                addSavedSongs(playlistSongs, savedSongs);
                addTopSongs(playlistSongs, topSongs);
                const lastPlayedDates = updateLastPlayedDates(playlists, playlistSongs, recentlyPlayedSongs);

                const dates = getDates();

                setLoadingMessage && setLoadingMessage("Calculating playlist statistics...");
                const playlistStats = computePlaylistStats(playlists, playlistSongs, topSongs, savedSongs, lastPlayedDates, dates);
                const playlistScores = computePlaylistScores(playlists, playlistStats);
                const metaStats = computeMetaStats(playlists, playlistSongs, savedSongs, playlistScores, userProfile);

            return { playlists, playlistSongs, playlistStats, playlistScores, metaStats, topSongs, savedSongs, lastPlayedDates }
        } catch (error) {
            console.error("Error in service")
            throw error;
        }
    };

    /*
     * refreshSinglePlaylist
     * Refreshes songs, stats, and scores for a specific playlist only
     */
    const refreshSinglePlaylist = async (playlistId, topSongs, savedSongs, lastPlayedDates) => {
        try {
            // getPlaylistSongs expects an array of playlist objects, so fetch just this one
            const playlistSongsResult = await getPlaylistSongs([{ id: playlistId }]);
            const refreshedSongs = playlistSongsResult[playlistId] || [];
            
            const enrichedSongs = refreshedSongs.map(song => ({
                ...song,
                isSaved: savedSongs.some(savedSong => savedSong.track.id === song.track.id),
                isTopShortTerm: topSongs["short_term"].some(topSong => topSong.id === song.track.id),
                isTopMediumTerm: topSongs["medium_term"].some(topSong => topSong.id === song.track.id),
                isTopLongTerm: topSongs["long_term"].some(topSong => topSong.id === song.track.id)
            }));
            
            const dates = getDates();
            const playlistStats = computePlaylistStats([{ id: playlistId }], { [playlistId]: enrichedSongs }, topSongs, savedSongs, lastPlayedDates, dates);
            const playlistScores = computePlaylistScores([{ id: playlistId }], playlistStats);
            
            return { playlistId, songs: enrichedSongs, stats: playlistStats[playlistId], scores: playlistScores[playlistId] };
        } catch (error) {
            console.error(`Error refreshing playlist ${playlistId}:`, error);
            throw error;
        }
    };

    return { retrieveAllData, refreshSinglePlaylist }
}

export default PlaylistDataManagerService;