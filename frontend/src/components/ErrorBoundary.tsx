import { Component, type ErrorInfo, type ReactNode } from 'react'

import { ErrorState } from '@/components/ui/primitives'

interface ErrorBoundaryProps {
  children: ReactNode
}

interface ErrorBoundaryState {
  error: Error | null
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  override state: ErrorBoundaryState = { error: null }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error }
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Unhandled dashboard error', error, info)
  }

  override render(): ReactNode {
    if (this.state.error) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-background p-6">
          <div className="w-full max-w-xl">
            <ErrorState
              title="Dashboard error"
              error={this.state.error}
              onRetry={() => window.location.reload()}
            />
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
