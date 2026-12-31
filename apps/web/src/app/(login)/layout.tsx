export default function LoginLayout({ children }: { children: React.ReactNode }) {
  return (
    <main
      id="main-content"
      className="min-h-screen flex items-center justify-center px-4 py-8 bg-gray-50 dark:bg-gray-900"
    >
      <div className="w-full max-w-sm">
        <p className="mb-6 text-center font-bold text-xl text-gray-900 dark:text-white">
          Agrupamento 61
          <span className="block text-sm font-normal text-gray-500 dark:text-gray-400">
            Santa Maria dos Olivais
          </span>
        </p>
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md p-6">{children}</div>
      </div>
    </main>
  )
}
