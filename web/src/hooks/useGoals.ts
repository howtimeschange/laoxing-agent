import { useState, useCallback, useEffect } from 'react';
import {
  checkGoal,
  createGoal,
  evalGoal,
  listGoals,
  getGoal,
  stopGoal,
  restartGoal,
  type CreateGoalParams,
} from '@/api/client';
import type { Goal } from '@/types';

export function useGoals() {
  const [goals, setGoals] = useState<Goal[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchGoals = useCallback(async (status?: string) => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await listGoals(status);
      setGoals(data.goals || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch goals');
    } finally {
      setIsLoading(false);
    }
  }, []);

  const fetchGoal = useCallback(async (goalId: string) => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await getGoal(goalId);
      return data.goal as Goal;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch goal');
      return null;
    } finally {
      setIsLoading(false);
    }
  }, []);

  const create = useCallback(async (params: CreateGoalParams) => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await createGoal(params);
      const newGoal = (data.goal || data) as Goal;
      setGoals((prev) => [newGoal, ...prev]);
      return newGoal;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create goal');
      return null;
    } finally {
      setIsLoading(false);
    }
  }, []);

  const stop = useCallback(async (goalId: string) => {
    setIsLoading(true);
    setError(null);
    try {
      await stopGoal(goalId);
      setGoals((prev) =>
        prev.map((g) =>
          g.id === goalId ? { ...g, status: 'stopped' as const } : g
        )
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to stop goal');
    } finally {
      setIsLoading(false);
    }
  }, []);

  const restart = useCallback(async (goalId: string) => {
    setIsLoading(true);
    setError(null);
    try {
      await restartGoal(goalId);
      setGoals((prev) =>
        prev.map((g) =>
          g.id === goalId ? { ...g, status: 'active' as const } : g
        )
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to restart goal');
    } finally {
      setIsLoading(false);
    }
  }, []);

  const check = useCallback(async (goalId: string) => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await checkGoal(goalId);
      await fetchGoals();
      return data;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to check goal');
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [fetchGoals]);

  const evaluate = useCallback(async (goalId: string) => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await evalGoal(goalId);
      await fetchGoals();
      return data;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to evaluate goal');
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [fetchGoals]);

  useEffect(() => {
    fetchGoals();
  }, [fetchGoals]);

  return {
    goals,
    isLoading,
    error,
    fetchGoals,
    fetchGoal,
    create,
    stop,
    restart,
    check,
    evaluate,
  };
}
