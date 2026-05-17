import { useEffect, useMemo, useState } from 'react';
import { PackageCheck, Search, Wrench } from 'lucide-react';
import { listSkills, loadSkill, type Skill } from '@/api/client';
import { EmptyPanel, SectionHeader, StatusBadge } from './dashboard/StatusPrimitives';

export function SkillBrowser() {
  const [skills, setSkills] = useState<Skill[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadingSkill, setLoadingSkill] = useState<string | null>(null);
  const [search, setSearch] = useState('');

  const filteredSkills = useMemo(() => {
    const query = search.toLowerCase();
    return skills.filter(
      (skill) =>
        skill.name.toLowerCase().includes(query) ||
        (skill.description || '').toLowerCase().includes(query) ||
        (skill.category || '').toLowerCase().includes(query),
    );
  }, [search, skills]);

  const loadSkills = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await listSkills();
      setSkills(data.skills || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载技能失败');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadSkills();
  }, []);

  const handleLoadSkill = async (skillId: string) => {
    setLoadingSkill(skillId);
    setError(null);
    try {
      await loadSkill(skillId);
      await loadSkills();
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载技能失败');
    } finally {
      setLoadingSkill(null);
    }
  };

  return (
    <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-7">
      <SectionHeader
        title="技能"
        description="浏览已安装的技能定义，并加载到 daemon 运行时。技能库保持可检查，不藏在聊天黑盒里。"
        action={
          <button type="button" onClick={loadSkills} className="btn btn-secondary">
            刷新
          </button>
        }
      />

      <div className="surface mb-5 p-4">
        <label className="relative block max-w-xl">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted)]" />
          <input
            type="text"
            placeholder="按名称、分类或描述搜索技能"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="input pl-9"
          />
        </label>
      </div>

      {error && (
        <div className="mb-5 rounded-lg border border-[#efbdca] bg-[#f8e3e8] px-4 py-3 text-sm text-[var(--error)]">
          {error}
          <button type="button" onClick={() => setError(null)} className="ml-3 font-medium underline">
            关闭
          </button>
        </div>
      )}

      {isLoading ? (
        <EmptyPanel title="正在加载技能" description="从 daemon 读取技能注册表。" />
      ) : filteredSkills.length === 0 ? (
        <EmptyPanel title="没有找到技能" description="换个搜索词，或先往工作区安装更多技能。" />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 2xl:grid-cols-3">
          {filteredSkills.map((skill) => (
            <article key={skill.id} className="surface flex min-h-[220px] flex-col p-5">
              <div className="mb-5 flex items-start justify-between gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--ink)] text-[var(--canvas)]">
                  <Wrench size={18} />
                </div>
                <StatusBadge status={skill.category || 'installed'} label={skill.category || 'installed'} />
              </div>
              <h3 className="text-lg font-semibold leading-tight">{skill.name}</h3>
              <p className="mt-3 flex-1 text-sm leading-6 text-[var(--body)]">{skill.description || '暂无描述。'}</p>
              <button
                type="button"
                onClick={() => handleLoadSkill(skill.id)}
                disabled={loadingSkill === skill.id}
                className="btn btn-secondary mt-5 w-full"
              >
                <PackageCheck size={16} />
                {loadingSkill === skill.id ? '加载中...' : '加载技能'}
              </button>
            </article>
          ))}
        </div>
      )}
    </main>
  );
}
