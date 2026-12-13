// The Remotes screen: the caller's own named drives, and, for an admin, any
// person's, chosen at the top, with adding and deleting them. Each remote
// belongs to one person. Adding and deleting both go through Undo.
//
// Names, drive names and addresses come from SharePoint, so every one goes
// through textContent. See the note at the top of dom.js.
//
// app.js does not know this screen. The line at the foot of the file starts it
// just before the sidebar is built (Nav.init), which is when a screen has to
// have un-hidden its section.
const SpRemotes = {
  admin: false,
  // Whose remotes are shown: 0 is the caller's own.
  owner: 0,

  async init( me ) {
    this.admin = me.role === "admin";
    this.me = me;
    Dom.show( Dom.get( "sp-remotes-panel" ) , true );
    if ( this.admin ) {
      Dom.show( Dom.get( "sp-remote-owner-card" ) , true );
      Dom.get( "sp-remote-owner" ).addEventListener( "change" , () => {
        this.owner = Number( Dom.get( "sp-remote-owner" ).value ) || 0;
        this.refresh();
      } );
      Dom.show( Dom.get( "sp-remote-add-card" ) , true );
      Dom.show( Dom.get( "sp-remotes-actions-column" ) , true );
      Dom.onSubmit( Dom.get( "sp-remote-form" ) , this.onAdd.bind( this ) );
      Dom.get( "sp-remote-kind" ).addEventListener( "change" , () => this.syncKind() );
      this.syncKind();
    }
    // An account or a remote may have changed on another screen.
    window.addEventListener( "nav" , () => {
      if ( Nav.current() === "sp-remotes" ) this.refresh();
    } );
    await Promise.all( [ this.fillAccounts() , this.fillOwners() , this.refresh() ] );
  },

  // The people an admin may pick, the admin first. Names go through textContent.
  async fillOwners() {
    if ( !this.admin ) return;
    try {
      const reply = await Api.request( "/api/admin/users?limit=1000" );
      const select = Dom.get( "sp-remote-owner" );
      const meId = this.me.id;
      const mine = Dom.el( "option" , { text: I18n.get( "sharepoint.owner_you" ).replace( "{name}" , () => this.me.display_name || "" ) , attrs: { value: "0" } } );
      const others = reply.users.filter( ( user ) => user.id !== meId ).map( ( user ) =>
        Dom.el( "option" , { text: user.display_name + " (#" + user.id + ")" , attrs: { value: String( user.id ) } } ) );
      Dom.swap( select , mine , ...others );
      select.value = String( this.owner );
      if ( select.value === "" ) { select.value = "0"; this.owner = 0; }
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  // The user_id a request names, when it is someone else's remote.
  withOwner( body ) {
    return this.owner ? Object.assign( {} , body , { user_id: this.owner } ) : body;
  },

  // Only the fields the chosen kind needs are shown.
  syncKind() {
    const kind = Dom.get( "sp-remote-kind" ).value;
    Dom.show( Dom.get( "sp-remote-drive-fields" ) , kind === "drive" );
    Dom.show( Dom.get( "sp-remote-site-fields" ) , kind === "site" );
  },

  // Only an https address is made a link: the text came from elsewhere.
  safeUrl( value ) {
    return typeof value === "string" && value.startsWith( "https://" ) ? value : "";
  },

  async fillAccounts() {
    if ( !this.admin ) return;
    try {
      const accounts = await Api.request( "/api/sp/accounts?limit=1000" );
      const select = Dom.get( "sp-remote-account" );
      const chosen = select.value;
      Dom.swap( select , Dom.el( "option" , { text: I18n.get( "sharepoint.account_default" ) , attrs: { value: "" } } ) ,
        ...accounts.accounts.map( ( account ) => Dom.el( "option" , { text: account.name , attrs: { value: account.name } } ) ) );
      if ( Array.from( select.options ).some( ( option ) => option.value === chosen ) ) select.value = chosen;
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  // What the form asks for, with only the fields its kind uses.
  body() {
    const value = ( id ) => Dom.get( id ).value.trim();
    const kind = Dom.get( "sp-remote-kind" ).value;
    const body = this.withOwner( { name: value( "sp-remote-name" ) , kind: kind , account: Dom.get( "sp-remote-account" ).value } );
    if ( kind === "drive" ) body.drive_id = value( "sp-remote-drive-id" );
    if ( kind === "site" ) {
      body.host = value( "sp-remote-host" );
      body.site = value( "sp-remote-site" );
      body.library = value( "sp-remote-library" );
    }
    return body;
  },

  path( name , verb ) {
    return "/api/admin/sp/remotes/" + encodeURIComponent( name ) + "/" + verb;
  },

  async onAdd( event ) {
    event.preventDefault();
    const body = this.body();
    let reply;
    try {
      reply = await Api.post( "/api/admin/sp/remotes" , body );
    } catch ( error ) {
      // When a site has several libraries, the text lists them.
      App.showError( error.message );
      return;
    }
    [ "sp-remote-name" , "sp-remote-drive-id" , "sp-remote-host" , "sp-remote-site" , "sp-remote-library" ].forEach( ( id ) => { Dom.get( id ).value = ""; } );
    await this.refresh();
    const key = reply.created ? "sharepoint.remote_added" : "sharepoint.remote_replaced";
    Dom.toast( I18n.get( key ).replace( "{name}" , () => reply.remote.name ) , "ok" );
    // Replacing one cannot be undone by deleting it: the old one would be lost.
    if ( reply.created ) {
      Undo.record( {
        label: I18n.get( "sharepoint.undo_added_remote" ),
        undo: async () => { await Api.post( this.path( reply.remote.name , "delete" ) , this.withOwner( {} ) ); await this.refresh(); },
        redo: async () => { await Api.post( "/api/admin/sp/remotes" , body ); await this.refresh(); },
      } );
    }
    Undo.saved( Dom.get( "sp-remote-form" ) );
  },

  // Delete asks nothing and offers Undo: the drive itself is not touched.
  deleteButton( remote ) {
    return Dom.el( "button" , {
      class: "btn btn-sm btn-outline-danger",
      text: I18n.get( "sharepoint.delete_button" ),
      attrs: { type: "button", "data-write": "" },
      on: { click: async () => {
        try {
          await Undo.run( {
            label: I18n.get( "sharepoint.undo_deleted_remote" ),
            toast: true,
            do: async () => { await Api.post( this.path( remote.name , "delete" ) , this.withOwner( {} ) ); await this.refresh(); },
            undo: async () => { await Api.post( this.path( remote.name , "restore" ) , this.withOwner( {} ) ); await this.refresh(); },
          } );
        } catch ( error ) { App.showError( error.message ); }
      } },
    } );
  },

  // Everyone sees whether a remote takes writes; an admin gets a switch. It
  // only matters while sharepoint.write_enabled is on, and only a browser
  // session may flip it, so it is not offered through Undo's API-key twin.
  writableCell( remote ) {
    const text = I18n.get( remote.writable ? "sharepoint.writable_yes" : "sharepoint.writable_no" );
    if ( !this.admin ) return Dom.el( "td" , { text: text } );
    const id = "sp-remote-writable-" + remote.name.replace( /[^A-Za-z0-9_-]/g , "_" );
    const label = I18n.get( "sharepoint.writable_label" ).replace( "{name}" , () => remote.name );
    const toggle = Dom.el( "input" , { class: "form-check-input" , attrs: { id: id , type: "checkbox" , role: "switch" , "aria-label": label , title: label , "data-write": "" } } );
    toggle.checked = remote.writable;
    toggle.addEventListener( "change" , async () => {
      const wanted = toggle.checked;
      toggle.disabled = true;
      try {
        await Api.post( this.path( remote.name , "writable" ) , this.withOwner( { writable: wanted } ) );
        const key = wanted ? "sharepoint.remote_made_writable" : "sharepoint.remote_made_read_only";
        Dom.toast( I18n.get( key ).replace( "{name}" , () => remote.name ) , "ok" );
        await this.refresh();
      } catch ( error ) {
        toggle.checked = !wanted;
        App.showError( error.message );
      } finally {
        toggle.disabled = false;
      }
    } );
    return Dom.el( "td" , { children: [ Dom.el( "div" , { class: "form-check form-switch mb-0" , children: [
      toggle , Dom.el( "label" , { class: "form-check-label" , attrs: { for: id } , text: text } ),
    ] } ) ] } );
  },

  linkCell( remote ) {
    const link = this.safeUrl( remote.web_url );
    if ( link === "" ) return Dom.el( "td" );
    const label = I18n.get( "sharepoint.open_link" ).replace( "{name}" , () => remote.name );
    return Dom.el( "td" , { children: [ Dom.el( "a" , {
      attrs: { href: link , target: "_blank" , rel: "noopener noreferrer" , "aria-label": label , title: label , "data-no-track": "" },
      children: [ Dom.el( "i" , { class: "bi bi-box-arrow-up-right" , attrs: { "aria-hidden": "true" } } ) ],
    } ) ] } );
  },

  async refresh() {
    const body = Dom.get( "sp-remotes-table" ).querySelector( "tbody" );
    await Pager.load( "sp-remotes-table" , "remotes" ,
      ( offset ) => {
        const query = [];
        if ( this.owner ) query.push( "user_id=" + this.owner );
        if ( offset ) query.push( "offset=" + offset );
        return Api.request( "/api/sp/remotes" + ( query.length ? "?" + query.join( "&" ) : "" ) );
      } ,
      ( remote ) => {
        const cells = [
          Dom.el( "td" , { class: "text-break" , text: remote.name } ),
          Dom.el( "td" , { text: remote.account } ),
          Dom.el( "td" , { text: remote.drive_type } ),
          Dom.el( "td" , { class: "text-break" , text: remote.drive_name } ),
          this.writableCell( remote ),
          this.linkCell( remote ),
        ];
        if ( this.admin ) cells.push( Dom.el( "td" , { children: [ Dom.rowActions( remote.name , [ this.deleteButton( remote ) ] ) ] } ) );
        body.appendChild( Dom.el( "tr" , { children: cells } ) );
      } );
  },
};
