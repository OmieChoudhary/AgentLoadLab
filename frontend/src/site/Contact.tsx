import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowRight, CheckCircle, LoaderCircle } from 'lucide-react'
import { profile } from './Product'
import { formEndpoint, inquiryFrom, sendInquiry, topics } from './inquiry'

const endpoint = formEndpoint(import.meta.env.VITE_FORMSPREE_FORM_ID)
const fields = [
  ['name', 'Your name', 100],
  ['email', 'Email address', 254],
  ['organization', 'Company or organization', 150],
  ['inquiry', 'What brings you here?', 0],
  ['message', 'Your message', 3000],
] as const

export function Contact() {
  const [topic, setTopic] = useState(() => inquiryFrom(location.search))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [failure, setFailure] = useState('')
  const [pending, setPending] = useState(false)
  const [sent, setSent] = useState(false)
  const busy = useRef(false)
  const restart = useRef(false)
  const success = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    if (sent) success.current?.focus()
    else if (restart.current) {
      restart.current = false
      document.getElementById('contact-name')?.focus()
    }
  }, [sent])

  useEffect(() => {
    function sync() {
      if (location.hash !== '#contact' || busy.current) return
      setTopic(inquiryFrom(location.search))
      setErrors({})
      setSent(false)
    }
    // Preserve scenario parameters and unsent text when following a contact link.
    function navigate(event: MouseEvent) {
      if (
        !(event.target instanceof Element) ||
        event.defaultPrevented ||
        event.button ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      )
        return
      const link = event.target.closest('a[href$="#contact"]')
      if (!(link instanceof HTMLAnchorElement) || link.origin !== location.origin) return
      event.preventDefault()
      const url = new URL(location.href)
      const next = link.getAttribute('href') === '#contact' ? '' : inquiryFrom(link.search)
      if (next) url.searchParams.set('inquiry', next)
      else url.searchParams.delete('inquiry')
      url.hash = 'contact'
      history.pushState(null, '', url)
      sync()
      const section = document.getElementById('contact')
      section?.focus({ preventScroll: true })
      section?.scrollIntoView()
    }
    document.addEventListener('click', navigate)
    window.addEventListener('popstate', sync)
    return () => {
      document.removeEventListener('click', navigate)
      window.removeEventListener('popstate', sync)
    }
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!endpoint || busy.current) return
    const form = event.currentTarget
    const data = new FormData(form)
    const invalid: Record<string, string> = {}
    for (const [key, label, limit] of fields) {
      const value = String(data.get(key) ?? '').trim()
      data.set(key, value)
      if (!value || (key === 'inquiry' && !topics.has(value))) {
        if (key === 'inquiry') invalid[key] = 'Choose a topic.'
        else if (key === 'message') invalid[key] = 'Enter a message.'
        else if (key !== 'organization') invalid[key] = label + ' is required.'
      } else if (limit && value.length > limit) invalid[key] = 'Use at most ' + limit + ' characters.'
      else if (key === 'email' && !(form.elements.namedItem(key) as HTMLInputElement).validity.valid)
        invalid[key] = 'Enter a valid email address.'
    }
    setFailure('')
    setErrors(invalid)
    const first = Object.keys(invalid)[0]
    if (first) {
      form.querySelector<HTMLElement>('[name="' + first + '"]')?.focus()
      return
    }
    busy.current = true
    setPending(true)
    const problem = await sendInquiry(endpoint, data)
    busy.current = false
    setPending(false)
    if (problem) setFailure(problem)
    else setSent(true)
  }

  const invitation = topic === 'media' || topic === 'speaking'
  return (
    <section id="contact" className="split" tabIndex={-1} aria-labelledby="contact-title">
      <div>
        <div className="kicker">Contact</div>
        <h2 id="contact-title">
          {invitation ? 'Media and speaking inquiries' : "Let's talk about your AI workload."}
        </h2>
        <p>
          {invitation
            ? 'Tell me about your audience, topic and deadline.'
            : 'What are you building, and which performance question would you like to investigate?'}
        </p>
        <strong>Om Choudhary, PhD</strong> · Founder
        <div className="links">
          <a href={profile}>GitHub ↗</a>
          <a href="#research">Research studies →</a>
        </div>
      </div>
      <div className="inquiry">
        {!endpoint ? (
          <p>
            Online inquiries are currently unavailable. Visit <a href={profile}>Om’s GitHub profile</a> for
            public contact options.
          </p>
        ) : sent ? (
          <div role="status">
            <CheckCircle color="var(--teal)" />
            <h3 ref={success} tabIndex={-1}>
              Thank you for reaching out.
            </h3>
            <p>Your inquiry has been submitted. I'll review your message and follow up if appropriate.</p>
            <button
              onClick={() => {
                setTopic('')
                setSent(false)
                restart.current = true
              }}
            >
              Send another inquiry
            </button>
          </div>
        ) : (
          <form method="post" noValidate onSubmit={submit} aria-busy={pending}>
            <fieldset disabled={pending}>
              <legend>* Required fields</legend>
              <input hidden name="_gotcha" tabIndex={-1} autoComplete="off" />
              {fields.map(([key, label, limit]) => {
                const id = 'contact-' + key
                const props = {
                  id,
                  name: key,
                  required: key !== 'organization',
                  'aria-invalid': !!errors[key],
                  'aria-describedby': errors[key] ? id + '-error' : undefined,
                  onChange: () => setErrors((old) => ({ ...old, [key]: '' })),
                }
                return (
                  <div key={key}>
                    <label htmlFor={id}>
                      {label} <span aria-hidden="true">{props.required ? '*' : '(optional)'}</span>
                    </label>
                    {key === 'inquiry' ? (
                      <select
                        {...props}
                        value={topic}
                        onChange={(e) => {
                          props.onChange()
                          setTopic(e.target.value)
                        }}
                      >
                        <option value="">Select a topic</option>
                        {[...topics].map(([value, text]) => (
                          <option key={value} value={value}>
                            {text}
                          </option>
                        ))}
                      </select>
                    ) : key === 'message' ? (
                      <textarea
                        {...props}
                        maxLength={limit}
                        rows={4}
                        placeholder={
                          invitation
                            ? 'Include any proposed dates or deadlines.'
                            : 'Describe your workload or question.'
                        }
                      />
                    ) : (
                      <input
                        {...props}
                        type={key === 'email' ? 'email' : 'text'}
                        maxLength={limit}
                        autoComplete={key}
                      />
                    )}
                    {errors[key] && <small id={id + '-error'}>{errors[key]}</small>}
                  </div>
                )
              })}
            </fieldset>
            <div role="alert">{failure}</div>
            <button className="primary" disabled={pending}>
              {pending ? (
                <>
                  Sending… <LoaderCircle size={18} />
                </>
              ) : (
                <>
                  Send inquiry <ArrowRight size={18} />
                </>
              )}
            </button>
          </form>
        )}
        <div className="sr" role="status">
          {pending ? 'Sending inquiry' : Object.values(errors).filter(Boolean).join(' ')}
        </div>
        <p id="privacy">
          Formspree processes your information and sends it to Om Choudhary to respond to your inquiry. Please
          avoid sensitive information.{' '}
          <a href="https://formspree.io/legal/privacy-policy/">Formspree privacy policy ↗</a>
        </p>
      </div>
    </section>
  )
}
