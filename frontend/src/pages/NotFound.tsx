import { Link } from 'react-router'
import { buttonClass, Card } from '../components/ui'

export default function NotFound() {
  return (
    <Card className="mx-auto mt-10 max-w-md p-6 text-center">
      <h1 className="text-lg font-semibold text-zinc-50">There is no page here</h1>
      <p className="mt-1 text-sm text-zinc-400">The address may be mistyped, or from an older version of the app.</p>
      <Link to="/" className={buttonClass('primary', 'md', 'mt-4')}>Go to Today</Link>
    </Card>
  )
}
