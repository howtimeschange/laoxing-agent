import { useState, useEffect } from 'react';
import { listSkills, loadSkill, type Skill } from '@/api/client';

export function SkillBrowser() {
  const [skills, setSkills] = useState<Skill[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadingSkill, setLoadingSkill] = useState<string | null>(null);
  const [search, setSearch] = useState('');

  useEffect(() => {
    loadSkills();
  }, []);

  const loadSkills = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await listSkills();
      setSkills(data.skills || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load skills');
    } finally {
      setIsLoading(false);
    }
  };

  const handleLoadSkill = async (skillId: string) => {
    setLoadingSkill(skillId);
    try {
      await loadSkill(skillId);
      // Refresh skills list
      await loadSkills();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load skill');
    } finally {
      setLoadingSkill(null);
    }
  };

  const filteredSkills = skills.filter((s) =>
    s.name.toLowerCase().includes(search.toLowerCase()) ||
    (s.description || '').toLowerCase().includes(search.toLowerCase())
  );

  return (
    <main className="flex-1 flex flex-col bg-[#0f0f0f] h-full overflow-hidden">
      <header className="border-b border-[#2a2a2a] p-4 bg-[#1a1a1a]">
        <h2 className="text-gray-300 font-medium text-lg">Skills</h2>
        <p className="text-gray-500 text-sm mt-1">Browse and load available skills</p>
      </header>

      <div className="p-4">
        <input
          type="text"
          placeholder="Search skills..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full max-w-md px-4 py-2 bg-[#1a1a1a] border border-[#2a2a2a] rounded-lg text-gray-300 placeholder-gray-500 focus:outline-none focus:border-blue-500"
        />
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 rounded-lg px-4 py-3 text-red-400 text-sm mb-4">
            {error}
            <button onClick={() => setError(null)} className="ml-3 underline">Dismiss</button>
          </div>
        )}

        {isLoading ? (
          <div className="text-center text-gray-500 py-8">Loading skills...</div>
        ) : filteredSkills.length === 0 ? (
          <div className="text-center text-gray-500 py-8">
            <p>No skills found</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredSkills.map((skill) => (
              <div
                key={skill.id}
                className="bg-[#1a1a1a] border border-[#2a2a2a] rounded-xl p-4 hover:border-[#3a3a3a] transition-colors"
              >
                <div className="flex items-start justify-between mb-2">
                  <h3 className="text-gray-200 font-medium">{skill.name}</h3>
                  {skill.category && (
                    <span className="px-2 py-0.5 bg-blue-500/20 text-blue-400 rounded text-xs">
                      {skill.category}
                    </span>
                  )}
                </div>
                <p className="text-gray-400 text-sm mb-4">
                  {skill.description || 'No description'}
                </p>
                <button
                  onClick={() => handleLoadSkill(skill.id)}
                  disabled={loadingSkill === skill.id}
                  className="w-full px-3 py-2 bg-blue-600/20 text-blue-400 rounded-lg text-sm hover:bg-blue-600/30 disabled:opacity-50 transition-colors"
                >
                  {loadingSkill === skill.id ? 'Loading...' : 'Load Skill'}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
