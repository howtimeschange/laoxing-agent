import { useState } from 'react';
import { useGoals } from '@/hooks/useGoals';
import type { Goal } from '@/types';

export function GoalPanel() {
  const { goals, isLoading, error, create, stop, restart, check, evaluate, fetchGoals } = useGoals();
  const [showForm, setShowForm] = useState(false);
  const [title, setTitle] = useState('');
  const [goalText, setGoalText] = useState('');
  const [criteria, setCriteria] = useState('');

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !goalText.trim()) return;
    
    const parsedCriteria = criteria
      .split('\n')
      .map((item) => item.trim())
      .filter(Boolean);

    await create({ title, goal_text: goalText, criteria: parsedCriteria });
    setTitle('');
    setGoalText('');
    setCriteria('');
    setShowForm(false);
  };

  return (
    <main className="flex-1 flex flex-col bg-[#0f0f0f] h-full overflow-hidden">
      <header className="border-b border-[#2a2a2a] p-4 flex items-center justify-between bg-[#1a1a1a]">
        <h2 className="text-gray-300 font-medium text-lg">Goals</h2>
        <div className="flex gap-2">
          <select
            onChange={(e) => fetchGoals(e.target.value || undefined)}
            className="bg-[#0f0f0f] border border-[#2a2a2a] text-gray-300 text-sm rounded-lg px-3 py-1.5 focus:outline-none focus:border-blue-500"
          >
            <option value="">All</option>
            <option value="active">Active</option>
            <option value="paused">Paused</option>
            <option value="completed">Completed</option>
            <option value="stopped">Stopped</option>
          </select>
          <button
            onClick={() => setShowForm(true)}
            className="px-4 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-sm transition-colors"
          >
            + New Goal
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto p-6">
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 rounded-lg px-4 py-3 text-red-400 text-sm mb-4">
            {error}
          </div>
        )}

        {showForm && (
          <form onSubmit={handleCreate} className="bg-[#1a1a1a] border border-[#2a2a2a] rounded-xl p-4 mb-6">
            <h3 className="text-gray-300 font-medium mb-4">Create New Goal</h3>
            <div className="space-y-4">
              <div>
                <label className="block text-gray-400 text-sm mb-1">Title</label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full bg-[#0f0f0f] border border-[#2a2a2a] rounded-lg px-3 py-2 text-gray-100 focus:outline-none focus:border-blue-500"
                  placeholder="Goal title"
                />
              </div>
              <div>
                <label className="block text-gray-400 text-sm mb-1">Goal</label>
                <textarea
                  value={goalText}
                  onChange={(e) => setGoalText(e.target.value)}
                  rows={3}
                  className="w-full bg-[#0f0f0f] border border-[#2a2a2a] rounded-lg px-3 py-2 text-gray-100 focus:outline-none focus:border-blue-500 resize-none"
                  placeholder="What should be accomplished?"
                />
              </div>
              <div>
                <label className="block text-gray-400 text-sm mb-1">Criteria (optional)</label>
                <textarea
                  value={criteria}
                  onChange={(e) => setCriteria(e.target.value)}
                  rows={2}
                  className="w-full bg-[#0f0f0f] border border-[#2a2a2a] rounded-lg px-3 py-2 text-gray-100 focus:outline-none focus:border-blue-500 resize-none"
                  placeholder="How will success be measured?"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!title.trim() || !goalText.trim()}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-lg text-sm transition-colors"
                >
                  Create Goal
                </button>
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="px-4 py-2 bg-[#2a2a2a] hover:bg-[#3a3a3a] text-gray-300 rounded-lg text-sm transition-colors"
                >
                  Cancel
                </button>
              </div>
            </div>
          </form>
        )}

        {isLoading && goals.length === 0 ? (
          <div className="text-center text-gray-500 py-8">Loading goals...</div>
        ) : goals.length === 0 ? (
          <div className="text-center text-gray-500 py-8">
            <p>No goals yet</p>
            <p className="text-sm mt-2">Create a goal to get started</p>
          </div>
        ) : (
          <div className="space-y-4">
            {goals.map((goal) => (
              <GoalCard
                key={goal.id}
                goal={goal}
                onStop={() => stop(goal.id)}
                onRestart={() => restart(goal.id)}
                onCheck={() => check(goal.id)}
                onEvaluate={() => evaluate(goal.id)}
              />
            ))}
          </div>
        )}
      </div>
    </main>
  );
}

interface GoalCardProps {
  goal: Goal;
  onStop: () => void;
  onRestart: () => void;
  onCheck: () => void;
  onEvaluate: () => void;
}

function GoalCard({ goal, onStop, onRestart, onCheck, onEvaluate }: GoalCardProps) {
  const statusColors: Record<string, string> = {
    active: 'bg-green-500/20 text-green-400',
    paused: 'bg-yellow-500/20 text-yellow-400',
    completed: 'bg-blue-500/20 text-blue-400',
    failed: 'bg-red-500/20 text-red-400',
    stopped: 'bg-gray-500/20 text-gray-400',
  };

  const formatTime = (timestamp: number) => {
    return new Date(timestamp).toLocaleString();
  };

  return (
    <div className="bg-[#1a1a1a] border border-[#2a2a2a] rounded-xl p-4">
      <div className="flex items-start justify-between mb-3">
        <div className="flex-1">
          <h3 className="text-gray-200 font-medium">{goal.title}</h3>
          <p className="text-gray-400 text-sm mt-1">{goal.goal_text}</p>
        </div>
        <span className={`px-2 py-1 rounded-full text-xs ${statusColors[goal.status]}`}>
          {goal.status}
        </span>
      </div>

      {goal.criteria.length > 0 && (
        <div className="mb-3">
          <p className="text-xs text-gray-500 mb-1">Criteria:</p>
          <ul className="text-sm text-gray-300 space-y-1">
            {goal.criteria.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex items-center justify-between pt-3 border-t border-[#2a2a2a]">
        <span className="text-xs text-gray-500">
          Created {formatTime(goal.created_at)}
        </span>
        <div className="flex gap-2">
          <button
            onClick={onCheck}
            className="px-3 py-1 bg-[#2a2a2a] text-gray-300 rounded-lg text-xs hover:bg-[#3a3a3a] transition-colors"
          >
            Check
          </button>
          <button
            onClick={onEvaluate}
            className="px-3 py-1 bg-blue-500/20 text-blue-300 rounded-lg text-xs hover:bg-blue-500/30 transition-colors"
          >
            Eval
          </button>
          {goal.status === 'active' && (
            <button
              onClick={onStop}
              className="px-3 py-1 bg-red-500/20 text-red-400 rounded-lg text-xs hover:bg-red-500/30 transition-colors"
            >
              Stop
            </button>
          )}
          {(goal.status === 'stopped' || goal.status === 'failed') && (
            <button
              onClick={onRestart}
              className="px-3 py-1 bg-green-500/20 text-green-400 rounded-lg text-xs hover:bg-green-500/30 transition-colors"
            >
              Restart
            </button>
          )}
        </div>
      </div>

      {goal.events && goal.events.length > 0 && (
        <div className="mt-4 pt-4 border-t border-[#2a2a2a]">
          <p className="text-xs text-gray-500 mb-2">Timeline</p>
          <div className="space-y-2">
            {goal.events.slice(-5).map((event) => (
              <div key={event.id ?? `${event.event_type}-${event.created_at}`} className="flex gap-2 text-xs">
                <span className="text-gray-500">{formatTime(event.created_at)}</span>
                <span className={`px-1.5 py-0.5 rounded ${
                  event.event_type === 'completed' ? 'bg-green-500/20 text-green-400' :
                  event.event_type === 'failed' ? 'bg-red-500/20 text-red-400' :
                  event.event_type === 'stopped' ? 'bg-gray-500/20 text-gray-400' :
                  'bg-blue-500/20 text-blue-400'
                }`}>
                  {event.event_type}
                </span>
                <span className="text-gray-400">
                  {event.details ? JSON.stringify(event.details) : ''}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
