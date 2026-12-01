import { ReactNode } from 'react'

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  return (
    <div className="flex h-screen bg-gray-100">
      <aside className="w-64 bg-gray-900 text-white">
        <div className="p-6 border-b border-gray-800">
          <h1 className="text-2xl font-bold">Financial Advisor</h1>
        </div>
        <nav className="p-6">
          <ul className="space-y-4">
            <li>
              <a href="/" className="hover:text-primary-500 transition">
                Dashboard
              </a>
            </li>
            <li>
              <a href="/ingestion" className="hover:text-primary-500 transition">
                Data Ingestion
              </a>
            </li>
          </ul>
        </nav>
      </aside>

      <main className="flex-1 overflow-auto">
        <div className="p-8">{children}</div>
      </main>
    </div>
  )
}
