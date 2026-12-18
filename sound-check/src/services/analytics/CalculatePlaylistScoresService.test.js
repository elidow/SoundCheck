import { renderHook } from '@testing-library/react';
import useCalculatePlaylistScoresService from './CalculatePlaylistScoresService';

describe('calculateTotalScoreGrade', () => {
    it.each([
        [100, 'A+'],
        [94, 'A+'],
        [93.9, 'A'],
        [87, 'A'],
        [86.9, 'A−'],
        [80, 'A−'],
        [79.9, 'B+'],
        [73, 'B+'],
        [72.9, 'B'],
        [67, 'B'],
        [66.9, 'B−'],
        [60, 'B−'],
        [59.9, 'C+'],
        [53, 'C+'],
        [52.9, 'C'],
        [47, 'C'],
        [46.9, 'C−'],
        [40, 'C−'],
        [39.9, 'D+'],
        [33, 'D+'],
        [32.9, 'D'],
        [27, 'D'],
        [26.9, 'D−'],
        [20, 'D−'],
        [19.9, 'F'],
        [0, 'F']
    ])('assigns %s to grade %s', (score, expectedGrade) => {
        const { result } = renderHook(() => useCalculatePlaylistScoresService());

        expect(result.current.calculateTotalScoreGrade(score)).toBe(expectedGrade);
    });
});
